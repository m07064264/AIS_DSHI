from ortools.sat.python import cp_model
from sqlalchemy import create_engine, text
import pandas as pd


DATABASE_URL = "postgresql://postgres:1@localhost:5432/dshi_db"
engine = create_engine(DATABASE_URL)

df_req = pd.read_sql('SELECT * FROM "schedule_request"', engine)
df_office = pd.read_sql('SELECT * FROM "office"', engine)
#df_students = pd.read_sql('SELECT * FROM "students"', engine)

cols = ['id', 'teacher_id', 'subject_id', 'lessons_per_week', 'required_office_type', 'group_id', 'student_id']
lessons = df_req[cols].to_dict(orient='records')

cols = ['id', 'name', 'number', 'type'] 
rooms = df_office.to_dict(orient='records') #каб1, каб2, каб3...

#cols = ['id', 'name']
#students = df_students[cols].to_dict(orient='records')

days = ["Пн", "Вт", "Ср", "Чт", "Пт"]
slots = ["9:00", "9:45", "10:30", "11:15", "14:00", "14:45", "15:30", "16:15", "17:00", "17:45", "18:30", "19:15"] #2 смена 14:00


model = cp_model.CpModel()

schedule = {}
# создание булевых переменных (0 или 1) для каждой комбинации урок+день+слот+комната
for l in lessons:
    for d in days:
        for s in slots:
            for r in rooms:
                schedule[(l["id"], d, s, r['name'])] = model.NewBoolVar(f"l{l['id']}_{d}_{s}_{r['name']}")

#правило 1: каждый урок должен пройти ровно один раз
for l in lessons:
    model.Add(
        sum(schedule[(l["id"], d, s, r['name'])] for d in days for s in slots for r in rooms) == l['lessons_per_week']
    )
#правило 2: в одном кабинете в одно время только 1 урок
for d in days:
    for s in slots:
        for r in rooms:
            model.Add(
                sum(schedule[(l["id"], d, s, r['name'])] for l in lessons) <= 1
            )
#правило 3: один учитель не может вести два урока одновременно
teachers = set(l["teacher_id"] for l in lessons)
for t in teachers:
    for d in days:
        for s in slots:
            teacher_lessons = [l for l in lessons if l["teacher_id"] == t]
            model.Add(
                sum(schedule[(l["id"], d, s, r['name'])] for l in teacher_lessons for r in rooms) <= 1
            )


#правило 4: уроки по одному и тому же индивидуальному
# предмету не могут ставиться в один и тот же день (групповых и разных инд. уроков это правило не касается)

# Индивидуальные занятия
individual_lessons = [
    lesson for lesson in lessons
    if pd.notna(lesson["student_id"])
]
for l in individual_lessons:
    for d in days:
        model.Add(
            sum(schedule[(l["id"], d, s, r['name'])] for s in slots for r in rooms) <= 1
    )

#правило 5: ученик не может быть на двух занятиях одновременно

for l in individual_lessons:
    for s in slots:
        for d in days:
            model.Add(
                sum(schedule[(other["id"], d, s, r['name'])] for other in individual_lessons
                    if other["student_id"] == l["student_id"] for r in rooms) <= 1
            )
#правило 6: группа не может быть на двух занятиях одновременно
group_lessons = [
    lesson for lesson in lessons if pd.notna(lesson['group_id'])
]
for l in group_lessons:
    for s in slots:
        for d in days:
            model.Add(
                sum(schedule[(other["id"], d, s, r['name'])] for other in group_lessons if other["group_id"] == l["group_id"] for r in rooms) <= 1
            )

#правило 7: групповое и индивидуальное занятие ученика не происходят в одно время
df_of_group = pd.read_sql('SELECT * FROM "of_group"', engine)
cols = ['student_id', 'group_id']
of_group = df_of_group[cols].to_dict(orient='records')
for group_lesson in group_lessons:

    group_students = [
        row["student_id"]
        for row in of_group
        if row["group_id"] == group_lesson["group_id"]
    ]

    for individual_lesson in individual_lessons:

        if individual_lesson["student_id"] in group_students:

            for s in slots:
                for d in days:
                    model.Add(
                        sum(
                            schedule[(group_lesson["id"], d, s, r["name"])]
                            for r in rooms
                        )
                        +
                        sum(
                            schedule[(individual_lesson["id"], d, s, r["name"])]
                            for r in rooms
                        )
                        <= 1
                    )


#запуск решателя
solver = cp_model.CpSolver()
status = solver.Solve(model)

#вывод в терминал

if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
    print("Расписание")
    for d in days:
        for s in slots:
            for r in rooms:
                for l in lessons:
                    if solver.Value(schedule[(l["id"], d, s, r['name'])]) == 1:
                        print(f"{d} | {s} | {r['name']} -> {l['id']}")
else:
    print("Невозможно составить расписание без конфликтов")