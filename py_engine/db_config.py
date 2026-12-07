"""Общие настройки подключения к БД для скриптов py_engine."""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import text

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_env_file(path: Path) -> None:
    """Читает KEY=VALUE из .env, не перезаписывая уже заданные переменные."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def resolve_database_url(explicit: str | None = None) -> str:
    """URL базы: аргумент -> переменная окружения -> backend/.env."""
    if explicit:
        return explicit
    load_env_file(PROJECT_ROOT / "backend" / ".env")
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit(
            "Не найден DATABASE_URL. Задайте переменную окружения "
            "или заполните backend/.env"
        )
    return url


def detect_hours_column(conn) -> str:
    """В базе поле называется lessons_per_week, в Prisma-схеме - hours_needed.

    Пока схема не сведена к одному имени, определяем колонку по факту.
    """
    columns = {
        row[0]
        for row in conn.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'schedule_request'"
            )
        )
    }
    for name in ("hours_needed", "lessons_per_week"):
        if name in columns:
            return name
    raise SystemExit(
        "В таблице schedule_request нет ни hours_needed, ни lessons_per_week"
    )
