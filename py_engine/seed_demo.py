#!/usr/bin/env python3
"""
Демонстрационные данные для проверки движка расписания.

Заполняет пустую базу школой-примером: слоты, кабинеты, преподаватели,
предметы, ученики, группы, состав групп и заявки на занятия.

Запуск:
    python seed_demo.py
    python seed_demo.py --force     # очистить таблицы, даже если там есть данные

ВНИМАНИЕ: скрипт делает TRUNCATE таблиц расписания. Не запускайте его на
базе с реальными данными без резервной копии.
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import create_engine, text

from db_config import detect_hours_column, resolve_database_url

TABLES = [
    "schedule_result",
    "teacher_availability",
    "of_group",
    "schedule_request",
    "groups",
    "students",
    "subject",
    "teacher",
    "office",
    "time_slot",
]

DAYS = ["Пн", "Вт", "Ср", "Чт", "Пт"]
TIMES = [
    ("09:00", "09:45"),
    ("10:00", "10:45"),
    ("11:00", "11:45"),
    ("14:00", "14:45"),
    ("15:00", "15:45"),
    ("16:00", "16:45"),
]

OFFICES = [
    (1, "Фортепиано 1", "101", "piano"),
    (2, "Фортепиано 2", "102", "piano"),
    (3, "Компьютерный класс", "201", "computer"),
    (4, "Универсальный", "202", "general"),
]

TEACHERS = [
    (1, "Иванова Анна Петровна", 18),
    (2, "Петрова Мария Сергеевна", 18),
    (3, "Сидоров Олег Иванович", 18),
    (4, "Козлов Дмитрий Андреевич", 18),
]

SUBJECTS = [
    (1, "Фортепиано"),
    (2, "Сольфеджио"),
    (3, "Вокал"),
    (4, "Хор"),
    (5, "Музыкальная литература"),
]

# В текущей схеме students.name - varchar(1), поэтому имена из одной буквы.
# Когда схема будет исправлена, здесь можно будет указать полные ФИО.
STUDENTS = [
    (1, "А"), (2, "Б"), (3, "В"), (4, "Г"),
    (5, "Д"), (6, "Е"), (7, "Ж"), (8, "З"),
]

# group_id, specialty (varchar(1)), year
GROUPS = [(1, "Ф", 1), (2, "Х", 2)]

MEMBERSHIPS = [
    (1, 1), (2, 1), (3, 1), (4, 1),
    (5, 2), (6, 2), (7, 2), (8, 2),
]

# id, teacher_id, subject_id, hours, required_office_type, group_id, student_id
REQUESTS = [
    (1, 1, 1, 2, "piano", 1, None),   # гр.1, фортепиано
    (2, 2, 2, 1, None, 1, None),      # гр.1, сольфеджио
    (3, 2, 5, 1, None, 1, None),      # гр.1, муз. литература
    (4, 1, 1, 2, "piano", 2, None),   # гр.2, фортепиано
    (5, 4, 4, 2, "general", 2, None), # гр.2, хор
    (6, 2, 2, 1, None, 2, None),      # гр.2, сольфеджио
    (7, 1, 1, 1, "piano", None, 1),   # уч.1, фортепиано (индивидуально)
    (8, 1, 1, 1, "piano", None, 2),   # уч.2, фортепиано
    (9, 3, 3, 1, None, None, 5),      # уч.5, вокал
    (10, 3, 3, 1, None, None, 6),     # уч.6, вокал
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Демо-данные АИС ДШИ")
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--force", action="store_true",
                        help="очистить таблицы, даже если в них есть данные")
    args = parser.parse_args()

    url = resolve_database_url(args.database_url)
    engine = create_engine(url)

    with engine.begin() as conn:
        counts = {
            table: conn.execute(text(f'SELECT count(*) FROM "{table}"')).scalar()
            for table in TABLES
        }
        filled = {table: n for table, n in counts.items() if n}
        if filled and not args.force:
            print("В базе уже есть данные:")
            for table, n in filled.items():
                print(f"  {table}: {n}")
            print("\nОстановлено. Запустите с --force, чтобы очистить и заполнить заново.")
            return 1

        hours_col = detect_hours_column(conn)

        conn.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))

        slots = []
        slot_id = 1
        for day in DAYS:
            for start, end in TIMES:
                slots.append(
                    {"id": slot_id, "day": day, "start": start, "end": end}
                )
                slot_id += 1
        conn.execute(
            text(
                "INSERT INTO time_slot (id, day_of_week, start_time, end_time) "
                "VALUES (:id, :day, :start, :end)"
            ),
            slots,
        )

        conn.execute(
            text("INSERT INTO office (id, name, number, type) "
                 "VALUES (:id, :name, :number, :type)"),
            [{"id": i, "name": n, "number": num, "type": t}
             for i, n, num, t in OFFICES],
        )
        conn.execute(
            text("INSERT INTO teacher (id, name, max_hours_per_week) "
                 "VALUES (:id, :name, :max_hours)"),
            [{"id": i, "name": n, "max_hours": h} for i, n, h in TEACHERS],
        )
        conn.execute(
            text("INSERT INTO subject (id, name) VALUES (:id, :name)"),
            [{"id": i, "name": n} for i, n in SUBJECTS],
        )
        conn.execute(
            text("INSERT INTO students (id, name) VALUES (:id, :name)"),
            [{"id": i, "name": n} for i, n in STUDENTS],
        )
        conn.execute(
            text("INSERT INTO groups (group_id, specialty, year) "
                 "VALUES (:id, :specialty, :year)"),
            [{"id": gid, "specialty": sp, "year": year} for gid, sp, year in GROUPS],
        )
        conn.execute(
            text("INSERT INTO of_group (student_id, group_id) "
                 "VALUES (:student_id, :group_id)"),
            [{"student_id": s, "group_id": g} for s, g in MEMBERSHIPS],
        )

        # доступность: все слоты, кроме пятницы у преподавателя 1
        # и понедельника у преподавателя 3
        friday = {s["id"] for s in slots if s["day"] == "Пт"}
        monday = {s["id"] for s in slots if s["day"] == "Пн"}
        availability = []
        for teacher_id, _, _ in TEACHERS:
            for slot in slots:
                if teacher_id == 1 and slot["id"] in friday:
                    continue
                if teacher_id == 3 and slot["id"] in monday:
                    continue
                availability.append(
                    {"teacher_id": teacher_id, "time_slot_id": slot["id"]}
                )
        conn.execute(
            text("INSERT INTO teacher_availability (teacher_id, time_slot_id) "
                 "VALUES (:teacher_id, :time_slot_id)"),
            availability,
        )

        conn.execute(
            text(
                f"INSERT INTO schedule_request "
                f"(id, teacher_id, subject_id, {hours_col}, "
                f" required_office_type, group_id, student_id) "
                f"VALUES (:id, :teacher_id, :subject_id, :hours, "
                f"        :office_type, :group_id, :student_id)"
            ),
            [
                {
                    "id": rid,
                    "teacher_id": teacher_id,
                    "subject_id": subject_id,
                    "hours": hours,
                    "office_type": office_type,
                    "group_id": group_id,
                    "student_id": student_id,
                }
                for (rid, teacher_id, subject_id, hours, office_type,
                     group_id, student_id) in REQUESTS
            ],
        )

        # после явных id сдвигаем последовательности, чтобы autoincrement не падал
        for table, column in (
            ("office", "id"),
            ("teacher", "id"),
            ("subject", "id"),
            ("students", "id"),
            ("schedule_request", "id"),
        ):
            conn.execute(
                text(
                    f"SELECT setval(pg_get_serial_sequence('{table}', '{column}'), "
                    f"COALESCE((SELECT max({column}) FROM {table}), 1))"
                )
            )

    total_hours = sum(row[3] for row in REQUESTS)
    print(f"Готово: {len(slots)} слотов, {len(OFFICES)} кабинетов, "
          f"{len(TEACHERS)} преподавателей, {len(REQUESTS)} заявок "
          f"({total_hours} ч в неделю)")
    print("Проверка движка: python schedule_solver_v2.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
