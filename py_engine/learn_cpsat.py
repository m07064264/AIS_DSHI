#!/usr/bin/env python3
"""
Мини-пример CP-SAT: как "расставить занятия" превращается в модель.

Запуск:
    python learn_cpsat.py

Читай сверху вниз: данные -> переменные -> правила -> цель -> решение.
В конце файла - упражнения, на которых проще всего почувствовать библиотеку.
"""

from ortools.sat.python import cp_model

# ---------------------------------------------------------------------------
# 1. ДАННЫЕ (крошечные, чтобы всё влезло в голову)
# ---------------------------------------------------------------------------

DAYS = ["Пн", "Вт", "Ср"]
SLOTS = ["09:00", "10:00"]
ROOMS = [101, 102]

# Занятие: (id, преподаватель, сколько раз в неделю нужно провести)
LESSONS = [
    (1, "A", 1),
    (2, "A", 1),
    (3, "B", 2),
    (4, "C", 1),
]

# Попробуй поставить 4: у занятия 3 всего 3 дня, а больше одного раза
# в день мы запрещаем -> решатель честно ответит INFEASIBLE.
L3_HOURS = 2
LESSONS = [(lid, t, L3_HOURS if lid == 3 else h) for lid, t, h in LESSONS]

# ---------------------------------------------------------------------------
# 2. ПЕРЕМЕННЫЕ
# ---------------------------------------------------------------------------
# Одна булева переменная = один вариант "занятие L стоит в день D, слот S,
# кабинет R". 1 - вариант выбран, 0 - нет. Больше ничего решатель не хранит.

model = cp_model.CpModel()

x = {}
for lesson_id, teacher, hours in LESSONS:
    for day in DAYS:
        for slot in SLOTS:
            for room in ROOMS:
                x[(lesson_id, day, slot, room)] = model.NewBoolVar(
                    f"L{lesson_id}_{day}_{slot}_{room}"
                )

# ---------------------------------------------------------------------------
# 3. ПРАВИЛА (ограничения)
# ---------------------------------------------------------------------------

# 3.1. Каждое занятие проводится ровно `hours` раз за неделю.
#      Это и есть "часы по учебному плану": sum по всем вариантам = hours.
for lesson_id, teacher, hours in LESSONS:
    model.Add(
        sum(x[(lesson_id, d, s, r)] for d in DAYS for s in SLOTS for r in ROOMS)
        == hours
    )

# 3.2. В одном кабинете в одно время - не больше одного занятия.
for d in DAYS:
    for s in SLOTS:
        for r in ROOMS:
            model.AddAtMostOne([x[(lid, d, s, r)] for lid, _, _ in LESSONS])

# 3.3. Преподаватель не может вести два занятия одновременно.
for teacher in {t for _, t, _ in LESSONS}:
    for d in DAYS:
        for s in SLOTS:
            model.AddAtMostOne(
                [
                    x[(lid, d, s, r)]
                    for lid, t, _ in LESSONS
                    if t == teacher
                    for r in ROOMS
                ]
            )

# 3.4. Одно занятие - не больше одного раза в день.
#      Без этого 2 часа подряд легко встанут в один день.
for lesson_id, _, _ in LESSONS:
    for d in DAYS:
        model.AddAtMostOne([x[(lesson_id, d, s, r)] for s in SLOTS for r in ROOMS])

# ---------------------------------------------------------------------------
# 4. ЦЕЛЬ (необязательно)
# ---------------------------------------------------------------------------
# Среди всех допустимых расписаний выбираем то, где занятия стоят раньше.
# Убери Minimize - получишь первое попавшееся допустимое решение.

slot_index = {s: i for i, s in enumerate(SLOTS)}
model.Minimize(
    sum(
        slot_index[s] * x[(lid, d, s, r)]
        for lid, _, _ in LESSONS
        for d in DAYS
        for s in SLOTS
        for r in ROOMS
    )
)

# ---------------------------------------------------------------------------
# 5. РЕШЕНИЕ
# ---------------------------------------------------------------------------

solver = cp_model.CpSolver()
solver.parameters.max_time_in_seconds = 10
# solver.parameters.log_search_progress = True  # включи, чтобы увидеть поиск
status = solver.Solve(model)

print("Статус:", solver.StatusName(status))
# OPTIMAL   - лучшее решение найдено
# FEASIBLE  - решение есть, но не доказано, что лучшее (обычно из-за лимита времени)
# INFEASIBLE- правил столько, что одновременное выполнение невозможно
# UNKNOWN   - время вышло, решения не нашли

if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
    print("Решения нет. Смотри упражнения в конце файла.")
    raise SystemExit(0)

print(f"Значение цели: {solver.ObjectiveValue():.0f}")
print(f"Время решения: {solver.WallTime():.2f} c\n")

for d in DAYS:
    print(d)
    for s in SLOTS:
        for r in ROOMS:
            for lid, teacher, _ in LESSONS:
                if solver.Value(x[(lid, d, s, r)]) == 1:
                    print(f"  {s}  каб.{r}  занятие {lid} (преп. {teacher})")

# Проверка своими руками: сколько раз попало каждое занятие.
print("\nПроверка:")
for lid, _, hours in LESSONS:
    got = sum(
        solver.Value(x[(lid, d, s, r)])
        for d in DAYS
        for s in SLOTS
        for r in ROOMS
    )
    print(f"  занятие {lid}: нужно {hours}, стоит {got}")

# ---------------------------------------------------------------------------
# УПРАЖНЕНИЯ (самый быстрый способ разобраться)
# ---------------------------------------------------------------------------
# 1. Поставь L3_HOURS = 4. Увидишь INFEASIBLE: 3 дня * максимум 1 раз в день.
# 2. Закомментируй правило 3.4 - и занятие 3 встанет два раза в один день.
# 3. Замени Minimize на Maximize - занятия уедут в конец дня.
# 4. Добавь третий кабинет в ROOMS - станет заметно свободнее.
# 5. Включи log_search_progress = True и посмотри, как решатель перебирает
#    варианты и отсекает заведомо плохие ветки.
# 6. Добавь правило "преподаватель B не работает по средам":
#       for s in SLOTS: for r in ROOMS:
#           model.Add(x[(3, "Ср", s, r)] == 0)
