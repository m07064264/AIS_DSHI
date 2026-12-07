#!/usr/bin/env python3
"""
Составление недельного расписания АИС ДШИ через CP-SAT (OR-Tools).

Что делает:
  * читает слоты, кабинеты, заявки, состав групп и доступность преподавателей
    из PostgreSQL;
  * строит модель, где каждая заявка получает ровно `hours` занятий в неделю
    (это и есть часы из учебного плана);
  * запрещает конфликты кабинетов, преподавателей, групп и учеников;
  * умеет работать без базы на синтетических данных (--demo);
  * с флагом --write сохраняет результат в schedule_result.

Примеры:
    python schedule_solver_v2.py --demo
    python schedule_solver_v2.py --demo --objective early
    python schedule_solver_v2.py --time-limit 60
    python schedule_solver_v2.py --write

Флаги для отладки "почему не решается":
    --ignore-availability   не учитывать доступность преподавателей
    --ignore-room-type      не учитывать тип кабинета
    --ignore-teacher-max    не учитывать max_hours_per_week
    --max-per-day 0         разрешить несколько занятий одной заявки в день
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import time as dtime

from ortools.sat.python import cp_model

from db_config import detect_hours_column, resolve_database_url

DAY_ORDER = {"пн": 0, "вт": 1, "ср": 2, "чт": 3, "пт": 4, "сб": 5, "вс": 6}


# ---------------------------------------------------------------------------
# Данные
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Slot:
    id: int
    day: str
    start: str
    end: str
    order: int = 0  # порядковый номер слота внутри дня


@dataclass(frozen=True)
class Room:
    id: int
    name: str
    type: str | None


@dataclass(frozen=True)
class Request:
    """Одна заявка = один предмет у одной группы или одного ученика."""

    id: int
    hours: int
    teacher_id: int | None = None
    subject_id: int | None = None
    office_type: str | None = None
    group_id: int | None = None
    student_id: int | None = None
    label: str = ""


@dataclass
class Dataset:
    slots: list[Slot]
    rooms: list[Room]
    requests: list[Request]
    # группа -> ученики, которые в ней состоят (из of_group)
    group_members: dict[int, set[int]] = field(default_factory=dict)
    # преподаватель -> слоты, когда он доступен
    availability: dict[int, set[int]] = field(default_factory=dict)
    teacher_max_hours: dict[int, int] = field(default_factory=dict)


def normalize_day(raw: str | None) -> str:
    key = (raw or "").strip().lower()
    for prefix, day in (("пн", "Пн"), ("вт", "Вт"), ("ср", "Ср"),
                        ("чт", "Чт"), ("пт", "Пт"), ("сб", "Сб"), ("вс", "Вс")):
        if key.startswith(prefix):
            return day
    return (raw or "?").strip()


def format_time(value) -> str:
    if isinstance(value, dtime):
        return f"{value.hour:02d}:{value.minute:02d}"
    return str(value)[:5]


def build_slots(rows) -> list[Slot]:
    """rows: (id, day_of_week, start_time, end_time)."""
    slots = [
        Slot(int(sid), normalize_day(day), format_time(start), format_time(end))
        for sid, day, start, end in rows
    ]
    slots.sort(key=lambda s: (DAY_ORDER.get(s.day.lower(), 99), s.start))
    order: dict[str, int] = {}
    result = []
    for slot in slots:
        idx = order.get(slot.day, 0)
        result.append(Slot(slot.id, slot.day, slot.start, slot.end, idx))
        order[slot.day] = idx + 1
    return result


def room_matches(room: Room, required: str | None) -> bool:
    if not required:
        return True
    return (room.type or "").strip().lower() == required.strip().lower()


# ---------------------------------------------------------------------------
# Загрузка из БД
# ---------------------------------------------------------------------------


def load_dataset(database_url: str) -> Dataset:
    from sqlalchemy import create_engine, text

    engine = create_engine(database_url)
    with engine.connect() as conn:
        hours_col = detect_hours_column(conn)

        slot_rows = conn.execute(
            text("SELECT id, day_of_week, start_time, end_time FROM time_slot")
        ).all()

        room_rows = conn.execute(text("SELECT id, name, type FROM office")).all()

        request_rows = conn.execute(
            text(
                f"""
                SELECT r.id, r.teacher_id, r.subject_id, r.{hours_col} AS hours,
                       r.required_office_type, r.group_id, r.student_id,
                       t.name AS teacher_name, s.name AS subject_name
                FROM schedule_request r
                LEFT JOIN teacher t ON t.id = r.teacher_id
                LEFT JOIN subject s ON s.id = r.subject_id
                ORDER BY r.id
                """
            )
        ).all()

        member_rows = conn.execute(
            text(
                "SELECT student_id, group_id FROM of_group "
                "WHERE student_id IS NOT NULL AND group_id IS NOT NULL"
            )
        ).all()

        availability_rows = conn.execute(
            text("SELECT teacher_id, time_slot_id FROM teacher_availability")
        ).all()

        teacher_rows = conn.execute(
            text("SELECT id, max_hours_per_week FROM teacher")
        ).all()

    ds = Dataset(
        slots=build_slots(slot_rows),
        rooms=[Room(int(rid), str(name), typ) for rid, name, typ in room_rows],
        requests=[],
    )

    for sid, gid in member_rows:
        ds.group_members.setdefault(int(gid), set()).add(int(sid))

    for tid, slot_id in availability_rows:
        ds.availability.setdefault(int(tid), set()).add(int(slot_id))

    for tid, limit in teacher_rows:
        if limit is not None:
            ds.teacher_max_hours[int(tid)] = int(limit)

    for (rid, teacher_id, subject_id, hours, office_type,
         group_id, student_id, teacher_name, subject_name) in request_rows:
        who = (
            f"гр.{group_id}"
            if group_id is not None
            else (f"уч.{student_id}" if student_id is not None else "без группы")
        )
        ds.requests.append(
            Request(
                id=int(rid),
                hours=int(hours) if hours is not None else 0,
                teacher_id=int(teacher_id) if teacher_id is not None else None,
                subject_id=int(subject_id) if subject_id is not None else None,
                office_type=office_type,
                group_id=int(group_id) if group_id is not None else None,
                student_id=int(student_id) if student_id is not None else None,
                label=f"{subject_name or 'предмет?'} / "
                      f"{teacher_name or 'препод?'} / {who}",
            )
        )

    if not ds.group_members:
        print("[предупреждение] of_group пуста: конфликты учеников внутри групп "
              "не проверяются")
    if not ds.availability:
        print("[предупреждение] teacher_availability пуста: считаем, что все "
              "преподаватели доступны всегда")

    return ds


# ---------------------------------------------------------------------------
# Демо-данные (без БД)
# ---------------------------------------------------------------------------


def demo_dataset() -> Dataset:
    times = [("09:00", "09:45"), ("10:00", "10:45"), ("11:00", "11:45"),
             ("14:00", "14:45"), ("15:00", "15:45"), ("16:00", "16:45")]
    slots = []
    sid = 1
    for day in ("Пн", "Вт", "Ср", "Чт", "Пт"):
        for idx, (start, end) in enumerate(times):
            slots.append(Slot(sid, day, start, end, idx))
            sid += 1

    rooms = [
        Room(1, "Фортепиано 1", "piano"),
        Room(2, "Фортепиано 2", "piano"),
        Room(3, "Компьютерный", "computer"),
        Room(4, "Универсальный", "general"),
    ]

    requests = [
        Request(1, 2, teacher_id=1, office_type="piano", group_id=1,
                label="Фортепиано / Иванова / гр.1"),
        Request(2, 1, teacher_id=2, group_id=1,
                label="Сольфеджио / Петрова / гр.1"),
        Request(3, 1, teacher_id=2, group_id=1,
                label="Муз. литература / Петрова / гр.1"),
        Request(4, 2, teacher_id=1, office_type="piano", group_id=2,
                label="Фортепиано / Иванова / гр.2"),
        Request(5, 2, teacher_id=4, office_type="general", group_id=2,
                label="Хор / Козлов / гр.2"),
        Request(6, 1, teacher_id=2, group_id=2,
                label="Сольфеджио / Петрова / гр.2"),
        Request(7, 1, teacher_id=1, office_type="piano", student_id=1,
                label="Фортепиано / Иванова / уч.1"),
        Request(8, 1, teacher_id=1, office_type="piano", student_id=2,
                label="Фортепиано / Иванова / уч.2"),
        Request(9, 1, teacher_id=3, student_id=5,
                label="Вокал / Сидоров / уч.5"),
        Request(10, 1, teacher_id=3, student_id=6,
                label="Вокал / Сидоров / уч.6"),
    ]

    return Dataset(
        slots=slots,
        rooms=rooms,
        requests=requests,
        group_members={1: {1, 2, 3, 4}, 2: {5, 6, 7, 8}},
        # преподаватель 1 не работает по пятницам, преподаватель 3 - по понедельникам
        availability={
            1: {s.id for s in slots if s.day != "Пт"},
            2: {s.id for s in slots},
            3: {s.id for s in slots if s.day != "Пн"},
            4: {s.id for s in slots},
        },
        teacher_max_hours={1: 18, 2: 18, 3: 18, 4: 18},
    )


# ---------------------------------------------------------------------------
# Подготовка и построение модели
# ---------------------------------------------------------------------------


def prepare(ds: Dataset, args) -> tuple[dict, list[str], list[str]]:
    """Считает допустимые слоты/кабинеты и проверяет входные данные.

    Возвращает (кандидаты, ошибки, предупреждения). Ошибка = модель заведомо
    нерешаема, предупреждение = данные подозрительные, но работать можно.
    """
    errors: list[str] = []
    warnings: list[str] = []
    candidates: dict[int, tuple[list[Slot], list[Room]]] = {}

    if not ds.slots:
        errors.append("в таблице time_slot нет слотов")
    if not ds.rooms:
        errors.append("в таблице office нет кабинетов")
    if errors:
        return candidates, errors, warnings

    for req in ds.requests:
        if req.hours <= 0:
            warnings.append(f"заявка {req.id} ({req.label}): часы = {req.hours}, пропущена")
            continue
        if req.group_id is not None and req.student_id is not None:
            warnings.append(
                f"заявка {req.id} ({req.label}): указаны и группа, и ученик"
            )
        if req.group_id is None and req.student_id is None:
            warnings.append(
                f"заявка {req.id} ({req.label}): не указана ни группа, ни ученик"
            )

        allowed = None
        if not args.ignore_availability and req.teacher_id in ds.availability:
            allowed = ds.availability[req.teacher_id]
        slots = [s for s in ds.slots if allowed is None or s.id in allowed]
        rooms = [
            r for r in ds.rooms
            if args.ignore_room_type or room_matches(r, req.office_type)
        ]

        if not slots:
            errors.append(
                f"заявка {req.id} ({req.label}): у преподавателя нет доступных слотов"
            )
        if not rooms:
            errors.append(
                f"заявка {req.id} ({req.label}): нет кабинетов типа "
                f"{req.office_type!r}"
            )
        if args.max_per_day and slots:
            days = len({s.day for s in slots})
            if req.hours > days:
                errors.append(
                    f"заявка {req.id} ({req.label}): {req.hours} ч, но доступно "
                    f"только {days} дн. при максимуме {args.max_per_day} в день"
                )
        candidates[req.id] = (slots, rooms)

    teacher_hours: dict[int, int] = defaultdict(int)
    for req in ds.requests:
        if req.hours > 0 and req.teacher_id is not None:
            teacher_hours[req.teacher_id] += req.hours
    if not args.ignore_teacher_max:
        for tid, hours in teacher_hours.items():
            limit = ds.teacher_max_hours.get(tid)
            if limit is not None and hours > limit:
                errors.append(
                    f"преподаватель {tid}: {hours} ч заявок больше лимита {limit} ч"
                )

    return candidates, errors, warnings


def build_model(ds: Dataset, candidates: dict, args):
    model = cp_model.CpModel()
    x: dict[tuple[int, int, int], cp_model.IntVar] = {}

    by_room_slot = defaultdict(list)
    by_teacher_slot = defaultdict(list)
    by_group_slot = defaultdict(list)
    by_student_slot = defaultdict(list)
    by_request_day = defaultdict(list)
    by_teacher = defaultdict(list)

    for req in ds.requests:
        if req.hours <= 0:
            continue
        slots, rooms = candidates[req.id]
        variables = []
        for slot in slots:
            for room in rooms:
                var = model.NewBoolVar(f"r{req.id}_s{slot.id}_o{room.id}")
                x[(req.id, slot.id, room.id)] = var
                variables.append(var)

                by_room_slot[(room.id, slot.id)].append(var)
                if req.teacher_id is not None:
                    by_teacher_slot[(req.teacher_id, slot.id)].append(var)
                    by_teacher[req.teacher_id].append(var)
                if req.group_id is not None:
                    by_group_slot[(req.group_id, slot.id)].append(var)

                # ученики: сам ученик + все участники его группы
                students = set()
                if req.student_id is not None:
                    students.add(req.student_id)
                if req.group_id is not None:
                    students |= ds.group_members.get(req.group_id, set())
                for student in students:
                    by_student_slot[(student, slot.id)].append(var)

                by_request_day[(req.id, slot.day)].append(var)

        # правило 1: ровно `hours` занятий в неделю
        model.Add(sum(variables) == req.hours)

    # правило 2: кабинет занят одним занятием
    # правило 3: преподаватель не ведёт два занятия одновременно
    # правило 5: ученик не может быть в двух местах одновременно
    # правило 6: группа не может быть в двух местах одновременно
    for mapping in (by_room_slot, by_teacher_slot, by_student_slot, by_group_slot):
        for variables in mapping.values():
            if len(variables) > 1:
                model.AddAtMostOne(variables)

    # правило 4: одна заявка - не больше max_per_day раз в день
    if args.max_per_day:
        for variables in by_request_day.values():
            if len(variables) > 1:
                model.AddAtMostOne(variables)

    # правило 7: недельная нагрузка преподавателя
    if not args.ignore_teacher_max:
        for tid, variables in by_teacher.items():
            limit = ds.teacher_max_hours.get(tid)
            if limit is not None:
                model.Add(sum(variables) <= limit)

    # цель: равномерно распределить нагрузку по дням или сдвинуть в ранние/поздние слоты
    slot_by_id = {s.id: s for s in ds.slots}
    if args.objective == "balance":
        day_load = defaultdict(list)
        for (_, slot_id, _), var in x.items():
            day_load[slot_by_id[slot_id].day].append(var)
        if len(day_load) > 1:
            max_load = model.NewIntVar(0, len(ds.slots), "max_load")
            model.AddMaxEquality(max_load, [sum(v) for v in day_load.values()])
            model.Minimize(max_load)
    elif args.objective in ("early", "late"):
        max_order = max((s.order for s in ds.slots), default=0)
        weights = {
            s.id: (s.order if args.objective == "early" else max_order - s.order)
            for s in ds.slots
        }
        model.Minimize(
            sum(weights[slot_id] * var for (_, slot_id, _), var in x.items())
        )

    return model, x


# ---------------------------------------------------------------------------
# Проверка и вывод
# ---------------------------------------------------------------------------


def validate(ds: Dataset, assignments: list[tuple[int, int, int]], max_per_day: int) -> list[str]:
    """Независимая проверка результата: не доверяем решателю на слово."""
    errors: list[str] = []
    request_by_id = {r.id: r for r in ds.requests}
    slot_by_id = {s.id: s for s in ds.slots}

    room_slot = defaultdict(int)
    teacher_slot = defaultdict(int)
    group_slot = defaultdict(int)
    student_slot = defaultdict(int)
    per_request = defaultdict(int)
    request_day = defaultdict(int)

    for request_id, slot_id, room_id in assignments:
        req = request_by_id[request_id]
        slot = slot_by_id[slot_id]

        room_slot[(room_id, slot_id)] += 1
        if req.teacher_id is not None:
            teacher_slot[(req.teacher_id, slot_id)] += 1
        if req.group_id is not None:
            group_slot[(req.group_id, slot_id)] += 1

        students = set()
        if req.student_id is not None:
            students.add(req.student_id)
        if req.group_id is not None:
            students |= ds.group_members.get(req.group_id, set())
        for student in students:
            student_slot[(student, slot_id)] += 1

        per_request[request_id] += 1
        request_day[(request_id, slot.day)] += 1

    for (room_id, slot_id), count in room_slot.items():
        if count > 1:
            errors.append(f"кабинет {room_id} дважды в слоте {slot_id}")
    for (teacher_id, slot_id), count in teacher_slot.items():
        if count > 1:
            errors.append(f"преподаватель {teacher_id} дважды в слоте {slot_id}")
    for (group_id, slot_id), count in group_slot.items():
        if count > 1:
            errors.append(f"группа {group_id} дважды в слоте {slot_id}")
    for (student_id, slot_id), count in student_slot.items():
        if count > 1:
            errors.append(f"ученик {student_id} дважды в слоте {slot_id}")
    for request_id, count in per_request.items():
        required = request_by_id[request_id].hours
        if count != required:
            errors.append(
                f"заявка {request_id}: нужно {required} ч, стоит {count}"
            )
    if max_per_day:
        for (request_id, day), count in request_day.items():
            if count > max_per_day:
                errors.append(
                    f"заявка {request_id}: {count} занятий в {day}, "
                    f"разрешено {max_per_day}"
                )
    return errors


def print_schedule(ds: Dataset, assignments: list[tuple[int, int, int]]) -> None:
    slot_by_id = {s.id: s for s in ds.slots}
    room_by_id = {r.id: r for r in ds.rooms}
    request_by_id = {r.id: r for r in ds.requests}

    rows = []
    for request_id, slot_id, room_id in assignments:
        slot = slot_by_id[slot_id]
        room = room_by_id[room_id]
        rows.append(
            (
                DAY_ORDER.get(slot.day.lower(), 99),
                slot.start,
                room.name,
                slot.day,
                request_by_id[request_id].label,
            )
        )

    current_day = None
    for _, start, room_name, day, label in sorted(rows):
        if day != current_day:
            print(f"\n{day}")
            current_day = day
        print(f"  {start}  {room_name:<18}  {label}")


def write_results(ds: Dataset, assignments: list[tuple[int, int, int]], database_url: str) -> None:
    from sqlalchemy import bindparam, create_engine, text

    request_by_id = {r.id: r for r in ds.requests}
    rows = [
        {
            "request_id": request_id,
            "teacher_id": request_by_id[request_id].teacher_id,
            "office_id": room_id,
            "time_slot_id": slot_id,
        }
        for request_id, slot_id, room_id in assignments
    ]
    request_ids = sorted({row["request_id"] for row in rows})

    engine = create_engine(database_url)
    with engine.begin() as conn:
        if request_ids:
            conn.execute(
                text(
                    "DELETE FROM schedule_result WHERE request_id IN :ids"
                ).bindparams(bindparam("ids", expanding=True)),
                {"ids": request_ids},
            )
        if rows:
            conn.execute(
                text(
                    "INSERT INTO schedule_result "
                    "(request_id, teacher_id, office_id, time_slot_id) "
                    "VALUES (:request_id, :teacher_id, :office_id, :time_slot_id)"
                ),
                rows,
            )
    print(f"\nЗаписано в schedule_result: {len(rows)} строк")


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="CP-SAT решатель расписания ДШИ")
    parser.add_argument("--demo", action="store_true",
                        help="синтетические данные без подключения к БД")
    parser.add_argument("--database-url", default=None,
                        help="по умолчанию берётся DATABASE_URL или backend/.env")
    parser.add_argument("--time-limit", type=float, default=30.0,
                        help="лимит времени решателя, секунды (по умолчанию 30)")
    parser.add_argument("--workers", type=int, default=8,
                        help="потоки решателя (по умолчанию 8, 1 = детерминированно)")
    parser.add_argument("--objective", choices=("balance", "early", "late", "none"),
                        default="balance",
                        help="цель: balance - ровно по дням, early/late - "
                             "сдвигать в начало/конец дня, none - без цели")
    parser.add_argument("--max-per-day", type=int, default=1,
                        help="сколько раз одна заявка может стоять в один день "
                             "(0 = без ограничения)")
    parser.add_argument("--write", action="store_true",
                        help="сохранить результат в schedule_result")
    parser.add_argument("--log", action="store_true",
                        help="печатать лог поиска решателя")
    parser.add_argument("--ignore-availability", action="store_true")
    parser.add_argument("--ignore-room-type", action="store_true")
    parser.add_argument("--ignore-teacher-max", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.demo and args.write:
        print("--write работает только с базой данных, без --demo")
        return 2

    if args.demo:
        ds = demo_dataset()
        database_url = None
    else:
        database_url = resolve_database_url(args.database_url)
        ds = load_dataset(database_url)

    print(
        f"Заявок: {len(ds.requests)}, слотов: {len(ds.slots)}, "
        f"кабинетов: {len(ds.rooms)}, групп: {len(ds.group_members)}"
    )

    candidates, errors, warnings = prepare(ds, args)
    for warning in warnings:
        print(f"[предупреждение] {warning}")
    if errors:
        print("\nМодель заведомо нерешаема:")
        for error in errors:
            print(f"  - {error}")
        print("\nПодсказка: попробуйте ослабить ограничения флагами "
              "--ignore-availability / --ignore-room-type / --max-per-day 0")
        return 2

    model, x = build_model(ds, candidates, args)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = args.time_limit
    solver.parameters.num_search_workers = args.workers
    solver.parameters.log_search_progress = args.log

    status = solver.Solve(model)
    print(f"\nСтатус: {solver.StatusName(status)}")

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        if status == cp_model.MODEL_INVALID:
            print(model.Validate())
        print("Расписание не составлено.")
        print("Что попробовать: --ignore-availability, --ignore-room-type, "
              "--max-per-day 0, увеличить --time-limit")
        return 1

    assignments = [
        (request_id, slot_id, room_id)
        for (request_id, slot_id, room_id), var in x.items()
        if solver.Value(var)
    ]

    if args.objective != "none":
        print(f"Значение цели: {solver.ObjectiveValue():.0f}")
    print(f"Время: {solver.WallTime():.2f} c, "
          f"переменных: {solver.NumBooleans()}, "
          f"конфликтов: {solver.NumConflicts()}")

    print_schedule(ds, assignments)

    errors = validate(ds, assignments, args.max_per_day)
    if errors:
        print("\nПроверка нашла ошибки:")
        for error in errors:
            print(f"  - {error}")
        return 3
    print("\nПроверка: конфликтов нет, все часы расставлены")

    if args.write:
        write_results(ds, assignments, database_url)

    return 0


if __name__ == "__main__":
    sys.exit(main())
