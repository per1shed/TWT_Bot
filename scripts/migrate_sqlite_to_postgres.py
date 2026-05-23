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

from sqlalchemy import Boolean, create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from models import Base, sync_postgres_sequences_for_engine  # noqa: E402

SOURCE_URL = (os.getenv("SOURCE_DATABASE_URL") or f"sqlite:///{os.path.join(PROJECT_ROOT, 'TWT_Bot.db')}").strip()
TARGET_URL = (os.getenv("TARGET_DATABASE_URL") or "").strip()

if not TARGET_URL:
    print("Задайте TARGET_DATABASE_URL (PostgreSQL).", file=sys.stderr)
    sys.exit(1)

# Старые статусы в SQLite → три актуальных (как в handlers/tasks.py и team.py)
LEGACY_TASK_STATUS = {
    "not_done": "not_done",
    "not_submitted": "not_submitted",
    "submitted": "submitted",
    "done_not_submitted": "not_submitted",
    "need_redo": "not_submitted",
    "done": "not_submitted",
    "need": "not_submitted",
    "submit": "submitted",
    "not": "not_done",
}

TASK_STATUS_TABLES = frozenset({"tasks", "team_tasks"})


def _map_task_status(value) -> str:
    if value is None:
        return "not_done"
    key = str(value).strip()
    return LEGACY_TASK_STATUS.get(key, "not_done")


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


def _sqlite_table_names(engine) -> set[str]:
    return set(inspect(engine).get_table_names())


def _postgres_columns(table_name: str) -> list[str]:
    table = Base.metadata.tables.get(table_name)
    if table is None:
        return []
    return [c.name for c in table.columns]


def _boolean_columns(table_name: str) -> set[str]:
    table = Base.metadata.tables.get(table_name)
    if table is None:
        return set()
    return {c.name for c in table.columns if isinstance(c.type, Boolean)}


def _normalize_rows(table_name: str, rows: list) -> tuple[list[dict], dict[str, int]]:
    bool_cols = _boolean_columns(table_name)
    status_remap: dict[str, int] = {}
    out: list[dict] = []
    for row in rows:
        d = dict(row)
        for col in bool_cols:
            if col in d and d[col] is not None:
                d[col] = bool(d[col])
        if table_name in TASK_STATUS_TABLES and "status" in d:
            old_status = d.get("status")
            new_status = _map_task_status(old_status)
            if old_status != new_status:
                key = f"{old_status!r} → {new_status}"
                status_remap[key] = status_remap.get(key, 0) + 1
            d["status"] = new_status
        out.append(d)
    return out, status_remap


def main() -> None:
    src_engine = create_engine(SOURCE_URL, connect_args={"check_same_thread": False} if SOURCE_URL.startswith("sqlite") else {})
    tgt_engine = create_engine(TARGET_URL, pool_pre_ping=True)

    Base.metadata.create_all(tgt_engine)

    SrcSession = sessionmaker(bind=src_engine)
    TgtSession = sessionmaker(bind=tgt_engine)

    src = SrcSession()
    tgt = TgtSession()
    sqlite_tables = _sqlite_table_names(src_engine)
    try:
        for table in TABLES_ORDER:
            if table not in Base.metadata.tables:
                continue
            if table not in sqlite_tables:
                print(f"  {table}: нет в SQLite, пропуск")
                continue
            rows = src.execute(text(f"SELECT * FROM {table}")).mappings().all()
            if not rows:
                print(f"  {table}: 0 строк")
                continue
            tgt.execute(text(f"TRUNCATE {table} RESTART IDENTITY CASCADE"))
            pg_cols = _postgres_columns(table)
            sqlite_cols = set(rows[0].keys())
            cols = [c for c in pg_cols if c in sqlite_cols]
            skipped = sorted(sqlite_cols - set(cols))
            if skipped:
                print(f"    колонки только в SQLite (не переносим): {', '.join(skipped)}")
            col_list = ", ".join(cols)
            placeholders = ", ".join(f":{c}" for c in cols)
            payload, status_remap = _normalize_rows(table, rows)
            payload = [{c: row[c] for c in cols} for row in payload]
            tgt.execute(
                text(f"INSERT INTO {table} ({col_list}) VALUES ({placeholders})"),
                payload,
            )
            print(f"  {table}: {len(rows)} строк")
            for label, count in sorted(status_remap.items()):
                print(f"    статусы: {label} — {count}")
        tgt.commit()
        n_seq = sync_postgres_sequences_for_engine(tgt_engine)
        print(f"  sequences: синхронизировано {n_seq} таблиц (MAX(id) → next id)")
        print("Готово.")
    except Exception:
        tgt.rollback()
        raise
    finally:
        src.close()
        tgt.close()


if __name__ == "__main__":
    main()
