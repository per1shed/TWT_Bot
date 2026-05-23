#!/usr/bin/env python3
"""
Синхронизация SERIAL/IDENTITY с MAX(id) в PostgreSQL.

Нужно после migrate_sqlite_to_postgres.py, если INSERT падает с duplicate key.

  docker compose exec bot python scripts/fix_postgres_sequences.py
"""

from __future__ import annotations

import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from models import sync_postgres_sequence, sync_postgres_sequences, DATABASE_URL, _IS_SQLITE  # noqa: E402


def main() -> None:
    if _IS_SQLITE:
        print("DATABASE_URL указывает на SQLite — скрипт только для PostgreSQL.", file=sys.stderr)
        sys.exit(1)
    print(f"БД: {DATABASE_URL.split('@')[-1] if '@' in DATABASE_URL else DATABASE_URL}")
    for table in ("subjects", "teams", "team_tasks"):
        if sync_postgres_sequence(table):
            print(f"{table}: sequence синхронизирован с MAX(id)")
        else:
            print(f"{table}: sequence не найден", file=sys.stderr)
    n = sync_postgres_sequences()
    print(f"Готово: обновлено последовательностей для {n} таблиц (все таблицы).")


if __name__ == "__main__":
    main()
