#!/usr/bin/env python3
"""Синхронизация PostgreSQL sequences с MAX(id).

  docker compose exec bot python scripts/fix_postgres_sequences.py
"""

from __future__ import annotations

import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from models import (  # noqa: E402
    DATABASE_URL,
    sync_postgres_sequence,
    sync_postgres_sequences,
    _PG_ID_SEQUENCE_TABLES,
)


def main() -> None:
    print(f"БД: {DATABASE_URL.split('@')[-1] if '@' in DATABASE_URL else DATABASE_URL}")
    for table in _PG_ID_SEQUENCE_TABLES:
        if sync_postgres_sequence(table):
            print(f"  ok: {table}")
    n = sync_postgres_sequences()
    print(f"Готово, таблиц: {n}")


if __name__ == "__main__":
    main()
