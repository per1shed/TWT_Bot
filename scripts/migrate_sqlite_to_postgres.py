#!/usr/bin/env python3
"""
Перенос данных из SQLite в PostgreSQL.

Пример:
  SOURCE_DATABASE_URL=sqlite:///./TWT_Bot.db \\
  TARGET_DATABASE_URL=postgresql://twt:secret@localhost:5432/twt_bot \\
  python scripts/migrate_sqlite_to_postgres.py
"""

from __future__ import annotations

import os
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from models import Base  # noqa: E402

SOURCE_URL = (os.getenv("SOURCE_DATABASE_URL") or f"sqlite:///{os.path.join(PROJECT_ROOT, 'TWT_Bot.db')}").strip()
TARGET_URL = (os.getenv("TARGET_DATABASE_URL") or "").strip()

if not TARGET_URL:
    print("Задайте TARGET_DATABASE_URL (PostgreSQL).", file=sys.stderr)
    sys.exit(1)

TABLES_ORDER = [
    "users",
    "teams",
    "subjects",
    "user_team_association",
    "tasks",
    "team_tasks",
    "files",
    "broadcast_campaigns",
    "broadcast_poll_instances",
    "poll_votes",
    "broadcast_pin_settings",
    "broadcast_pin_log",
]


def main() -> None:
    src_engine = create_engine(SOURCE_URL, connect_args={"check_same_thread": False} if SOURCE_URL.startswith("sqlite") else {})
    tgt_engine = create_engine(TARGET_URL, pool_pre_ping=True)

    Base.metadata.create_all(tgt_engine)

    SrcSession = sessionmaker(bind=src_engine)
    TgtSession = sessionmaker(bind=tgt_engine)

    src = SrcSession()
    tgt = TgtSession()
    try:
        for table in TABLES_ORDER:
            if table not in Base.metadata.tables:
                continue
            rows = src.execute(text(f"SELECT * FROM {table}")).mappings().all()
            if not rows:
                print(f"  {table}: 0 строк")
                continue
            tgt.execute(text(f"TRUNCATE {table} RESTART IDENTITY CASCADE"))
            cols = list(rows[0].keys())
            col_list = ", ".join(cols)
            placeholders = ", ".join(f":{c}" for c in cols)
            tgt.execute(
                text(f"INSERT INTO {table} ({col_list}) VALUES ({placeholders})"),
                [dict(r) for r in rows],
            )
            print(f"  {table}: {len(rows)} строк")
        tgt.commit()
        print("Готово.")
    except Exception:
        tgt.rollback()
        raise
    finally:
        src.close()
        tgt.close()


if __name__ == "__main__":
    main()
