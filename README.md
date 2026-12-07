# АИС ДШИ

Автоматизированная информационная система детской школы искусств: учёт учеников, групп, преподавателей и кабинетов + автоматическое составление расписания занятий.

## Стек

| Часть | Технологии |
|---|---|
| Frontend | React 19, TypeScript, Vite, TailwindCSS |
| Backend | Node.js, Express 5, Prisma, PostgreSQL |
| Движок расписания | Python, OR-Tools (CP-SAT), SQLAlchemy, pandas |

## Требования

- **Node.js 20+** (проверено на 26.x) — https://nodejs.org
- **PostgreSQL 14+** — локально на `localhost:5432`
- **Python 3.10+** — нужен только для движка расписания
- **Git** — https://git-scm.com

Скрипты `.bat` рассчитаны на Windows. На Linux/macOS те же команды выполняются вручную (см. раздел «Ручной запуск»).

---

## Быстрый старт с нуля (новый компьютер)

### 1. Клонировать репозиторий

```bat
git clone <ссылка-на-репозиторий> AIS_DSHI
cd AIS_DSHI
```

### 2. Установить зависимости

```bat
install.bat
```

Скрипт сам:
- проверит Node.js;
- выполнит `npm install` в `backend` и `frontend`;
- создаст `backend\.env` из `backend\.env.example`, если файла ещё нет;
- сгенерирует Prisma Client.

### 3. Настроить `backend\.env`

Открыть `backend\.env` и указать свои данные PostgreSQL:

```env
DATABASE_URL="postgresql://postgres:ВАШ_ПАРОЛЬ@localhost:5432/dshi_db?schema=public"
```

### 4. Создать базу данных

Через `psql`:

```bat
psql -U postgres -c "CREATE DATABASE dshi_db;"
```

Или через pgAdmin: правой кнопкой по `Databases` → `Create` → `Database` → имя `dshi_db`.

Затем создать таблицы по схеме Prisma:

```bat
cd backend
npx prisma db push
cd ..
```

> Если у вас есть дамп реальной базы, вместо `db push` восстановите его:
> `psql -U postgres -d dshi_db -f dump.sql`

### 5. Запустить

```bat
start.bat
```

Откроются два окна (бэкенд и фронтенд) и браузер на http://localhost:5173.

**Готово.** Чтобы остановить проект — закройте оба окна консоли.

---

## Ручной запуск (без `start.bat`)

Два терминала из корня проекта:

```bat
:: Терминал 1 — бэкенд
cd backend
npm run dev
```

```bat
:: Терминал 2 — фронтенд
cd frontend
npm run dev
```

Адреса:

- Frontend: http://localhost:5173
- Backend: http://localhost:5000

## Тестовые аккаунты

Сейчас авторизация — заглушка в `backend/src/index.ts`:

| Логин | Пароль | Роль |
|---|---|---|
| `admin` | `123` | администратор |
| `spiderman` | `123` | ученик |

---

## Структура проекта

```
AIS_DSHI/
├── backend/                 # Express + Prisma
│   ├── prisma/
│   │   └── schema.prisma    # схема БД
│   ├── src/
│   │   ├── index.ts         # точка входа, API
│   │   └── generated/       # Prisma Client (генерируется, в git не хранится)
│   ├── .env                 # секреты (в git не хранится)
│   └── .env.example         # шаблон настроек
├── frontend/                # React + Vite + Tailwind
│   └── src/
│       ├── pages/           # страницы (auth, admin, profile)
│       ├── styles/          # CSS и переменные темы
│       └── App.tsx          # роутинг
├── py_engine/               # движок расписания (CP-SAT / OR-Tools)
│   ├── learn_cpsat.py       # мини-пример: как устроена модель
│   ├── schedule_solver_v2.py# рабочий решатель
│   ├── seed_demo.py         # демонстрационные данные в БД
│   ├── db_config.py         # общие настройки подключения к БД
│   ├── schedule_solver.py   # первый прототип (оставлен для истории)
│   └── requirements.txt
├── install.bat              # установка зависимостей
├── start.bat                # запуск бэкенда и фронтенда
└── README.md
```

## Полезные команды

### Backend (`cd backend`)

| Команда | Что делает |
|---|---|
| `npm run dev` | запуск с автоперезагрузкой (`tsx watch`) |
| `npm run studio` | Prisma Studio — просмотр/редактирование БД в браузере |
| `npx prisma generate` | пересобрать Prisma Client после правки схемы |
| `npx prisma db push` | применить схему к базе (без миграций) |
| `npx prisma db pull` | стянуть схему из существующей базы |

### Frontend (`cd frontend`)

| Команда | Что делает |
|---|---|
| `npm run dev` | dev-сервер Vite |
| `npm run build` | production-сборка в `dist/` |
| `npm run preview` | локальный просмотр собранной версии |
| `npm run lint` | проверка кода (oxlint) |

## Движок расписания (Python)

Нужен Python 3.10+.

```bat
cd py_engine
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 1. Понять, как устроена модель

```bat
python learn_cpsat.py
```

Маленький пример на 4 занятия: переменные, ограничения, цель, статусы решателя. В конце файла — упражнения: сломать ограничение и посмотреть, что ответит решатель.

### 2. Залить демо-данные

```bat
python seed_demo.py
```

Создаёт школу-пример: 30 слотов, 4 кабинета, 4 преподавателя, 2 группы, 10 заявок на 13 часов в неделю.

> Скрипт очищает таблицы расписания (`TRUNCATE`). Не запускайте его на базе с реальными данными без резервной копии.

### 3. Составить расписание

```bat
python schedule_solver_v2.py
```

Читает `DATABASE_URL` из `backend/.env`, строит модель, печатает расписание и самопроверку. С флагом `--write` сохраняет результат в `schedule_result`:

```bat
python schedule_solver_v2.py --write
```

Без базы, на встроенных данных:

```bat
python schedule_solver_v2.py --demo
```

### Флаги

| Флаг | Смысл |
|---|---|
| `--demo` | синтетические данные, без PostgreSQL |
| `--objective balance\|early\|late\|none` | цель: равномерно по дням (по умолчанию), в начало/конец дня, без цели |
| `--max-per-day N` | сколько раз одна заявка может стоять в день (по умолчанию 1, `0` — без ограничения) |
| `--time-limit 60` | лимит времени решателя в секундах |
| `--workers 8` | потоки решателя (`1` — детерминированный результат) |
| `--write` | записать результат в `schedule_result` |
| `--log` | печатать лог поиска |
| `--ignore-availability`, `--ignore-room-type`, `--ignore-teacher-max` | ослабить ограничения, чтобы найти причину нерешаемости |

### Что учитывает модель

1. Каждая заявка получает ровно `hours` занятий в неделю — это и есть часы из учебного плана.
2. Кабинет не принимает два занятия одновременно.
3. Преподаватель не ведёт два занятия одновременно.
4. Одна заявка — не больше `--max-per-day` раз в день.
5. Ученик не может быть в двух местах одновременно (индивидуальные + групповые через `of_group`).
6. Группа не может быть в двух местах одновременно.
7. Недельная нагрузка преподавателя не превышает `max_hours_per_week`.
8. Учитываются `teacher_availability` и `required_office_type`.

> `schedule_solver.py` — первый прототип, оставлен для истории. Рабочая версия — `schedule_solver_v2.py`.

---

## Git: что не коммитится

- `node_modules/` — ставятся через `npm install` (раньше были в репозитории, теперь убраны из индекса).
- `backend/.env` — личные настройки и пароли.
- `backend/src/generated/` — Prisma Client, генерируется автоматически.
- `.continue/` — локальные конфиги AI-агентов, внутри могут быть API-ключи.
- `.venv/`, `__pycache__/`, `dist/`, логи, файлы ОС и редакторов.

**Важно:** если в `.continue/agents/new-config.yaml` был настоящий API-ключ и он успел попасть в историю git — ключ нужно отозвать и выпустить новый.

## Решение проблем

**`npm` не запускается в PowerShell**
Выполните один раз:
```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```
Либо запускайте команды в `cmd.exe`.

**Порт занят (`EADDRINUSE`)**
```bat
netstat -ano | findstr :5173
taskkill /PID <PID> /F
```
То же для порта `5000`.

**`@prisma/client did not initialize yet`**
```bat
cd backend
npx prisma generate
```

**`P1001: Can't reach database server`**
- не запущен PostgreSQL;
- неверный `DATABASE_URL` в `backend/.env`;
- база `dshi_db` не создана.

**`prisma skills sync` при `npm install`**
Это опечатка в `package.json` (должно быть `prisma generate`). На установку не влияет — ошибка подавляется. Prisma Client генерируется отдельным шагом в `install.bat`.

**Кракозябры или ошибки путей**
Если проект лежит в папке с русскими буквами и что-то ломается — перенесите его в путь без кириллицы и пробелов, например `C:\dev\AIS_DSHI`.
