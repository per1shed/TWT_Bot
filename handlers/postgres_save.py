"""Повтор INSERT после синхронизации PostgreSQL sequence (после миграции с явными id)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TypeVar

from sqlalchemy.exc import IntegrityError

from models import _IS_SQLITE, sync_postgres_sequence

logger = logging.getLogger(__name__)

T = TypeVar("T")


def integrity_constraint_name(exc: IntegrityError) -> str:
    diag = getattr(getattr(exc, "orig", None), "diag", None)
    return (getattr(diag, "constraint_name", None) or str(exc)).lower()


def is_pkey_integrity_error(exc: IntegrityError) -> bool:
    return "pkey" in integrity_constraint_name(exc)


def run_with_pkey_sequence_retry(
    table: str,
    operation: Callable[[], T],
    *,
    log_label: str,
) -> T:
    """
    Выполнить operation(); при duplicate key по primary key — sync sequence и повторить один раз.
    """
    try:
        return operation()
    except IntegrityError as exc:
        logger.exception("%s (IntegrityError)", log_label)
        if _IS_SQLITE or not is_pkey_integrity_error(exc):
            raise
        sync_postgres_sequence(table)
        return operation()
