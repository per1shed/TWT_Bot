"""Экран «Система» в админке — короткий статус бота и PostgreSQL."""

from __future__ import annotations

import html
import os
import socket
import subprocess
import time
from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from config import ADMIN_IDS, APP_ENV, APP_VERSION, PROJECT_ROOT
from models import DATABASE_URL, Subject, Task, User


def _app_version_display() -> str:
    if APP_VERSION:
        return APP_VERSION
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=PROJECT_ROOT,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
        return out.decode().strip()
    except Exception:
        return "—"


def _format_uptime(seconds: int) -> str:
    days, rem = divmod(max(0, seconds), 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    if days:
        return f"{days}д {hours}ч {minutes}м"
    if hours:
        return f"{hours}ч {minutes}м"
    return f"{minutes}м"


def _safe_db_label() -> str:
    try:
        from sqlalchemy.engine.url import make_url

        url = make_url(DATABASE_URL)
        host = url.host or "localhost"
        db = url.database or "—"
        return f"PostgreSQL · {host}/{db}"
    except Exception:
        return "PostgreSQL"


def _in_docker() -> bool:
    return os.path.exists("/.dockerenv")


def _bytes_to_mb(n: Optional[float]) -> str:
    if n is None:
        return "—"
    return f"{n / (1024 * 1024):.1f}"


def _db_size_mb(session: Session) -> str:
    try:
        size = session.execute(
            text("SELECT pg_database_size(current_database())")
        ).scalar()
        return _bytes_to_mb(float(size) if size is not None else None)
    except Exception:
        return "—"


def _probe_db_ms(session: Session) -> float:
    t0 = time.perf_counter()
    session.execute(text("SELECT 1")).scalar()
    return (time.perf_counter() - t0) * 1000


def _status_line(db_ms: float) -> str:
    if db_ms < 40:
        return "🟢 Всё в порядке"
    if db_ms < 150:
        return "🟡 База отвечает медленнее обычного"
    return "🔴 База отвечает очень медленно"


def _disk_free_line() -> str:
    try:
        disk = os.statvfs(PROJECT_ROOT)
        free_gb = (disk.f_bavail * disk.f_frsize) / (1024**3)
        total_gb = (disk.f_blocks * disk.f_frsize) / (1024**3)
        return f"{free_gb:.0f} из {total_gb:.0f} ГБ свободно"
    except (OSError, AttributeError):
        try:
            import shutil

            usage = shutil.disk_usage(PROJECT_ROOT)
            free_gb = usage.free / (1024**3)
            total_gb = usage.total / (1024**3)
            return f"{free_gb:.0f} из {total_gb:.0f} ГБ свободно"
        except OSError:
            return "—"


def build_admin_system_info_html(session: Session, bot_start_time: float) -> str:
    """Короткий понятный экран «Система»."""
    bot_uptime = _format_uptime(int(time.time() - bot_start_time))
    version = html.escape(_app_version_display())
    env = "продакшен" if APP_ENV == "production" else "разработка"
    db_label = html.escape(_safe_db_label())
    db_ms = _probe_db_ms(session)
    db_size = _db_size_mb(session)
    status = _status_line(db_ms)

    users = session.query(User).count()
    subjects = session.query(Subject).count()
    tasks = session.query(Task).count()

    docker = "да" if _in_docker() else "нет"
    host = html.escape(socket.gethostname()[:40])

    return (
        "🖥 <b>Система</b>\n\n"
        f"{status}\n\n"
        f"⏱ Бот работает: <b>{bot_uptime}</b>\n"
        f"📦 Версия: <code>{version}</code>\n"
        f"⚙️ Режим: <b>{html.escape(env)}</b>\n"
        f"👑 Админов: <b>{len(ADMIN_IDS)}</b>\n\n"
        f"🗄 База: <b>{db_label}</b>\n"
        f"💾 Размер: <b>{db_size}</b> МБ\n"
        f"⚡️ Отклик: <b>{db_ms:.0f}</b> мс\n\n"
        f"📊 <b>Данные</b>\n"
        f"• Пользователи: <b>{users}</b>\n"
        f"• Предметы: <b>{subjects}</b>\n"
        f"• Работы: <b>{tasks}</b>\n\n"
        f"🖥 Хост: <code>{host}</code>\n"
        f"🐳 Docker: <b>{docker}</b>\n"
        f"💿 Диск: <b>{html.escape(_disk_free_line())}</b>"
    )
