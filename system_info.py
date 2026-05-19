"""Сборка экрана «Системная информация» (PostgreSQL + Docker, с fallback для SQLite)."""

from __future__ import annotations

import html
import os
import socket
import subprocess
import time
from threading import Lock
from typing import Any, Optional
from urllib.parse import urlparse

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from config import ADMIN_IDS, APP_ENV, APP_VERSION, DATABASE_PATH, PROJECT_ROOT, UPLOADS_DIR
from models import DATABASE_URL, File, Subject, Task, Team, TeamTask, User

_db_probe_lock = Lock()
_db_probe_peak_total_ms: float = 0.0
_db_probe_peak_epoch: float = 0.0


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
    return f"{days}д {hours}ч {minutes}м"


def _latency_load_score_0_100(ms: float) -> int:
    if ms <= 10:
        return int(min(69, ms * 3.8))
    if ms <= 45:
        return int(38 + (ms - 10) * (32 / 35))
    if ms <= 110:
        return int(70 + (ms - 45) * (30 / 65))
    return 100


def _volume_load_score_0_100(nu: int, tasks_total: int) -> int:
    u = (nu / 2800.0) * 100 if nu else 0.0
    t = (tasks_total / 70000.0) * 100 if tasks_total else 0.0
    return int(min(100, max(u, t)))


def _combined_db_load_0_100(probe_ms: float, peak_ms: float, nu: int, tasks_total: int) -> int:
    ms = max(probe_ms, peak_ms)
    return min(100, max(_latency_load_score_0_100(ms), _volume_load_score_0_100(nu, tasks_total)))


def _session_dialect(session: Session) -> str:
    bind = session.get_bind()
    if isinstance(bind, Engine):
        return bind.dialect.name
    return bind.dialect.name


def _is_postgres(session: Session) -> bool:
    return _session_dialect(session) == "postgresql"


def _safe_db_url_label() -> str:
    try:
        from sqlalchemy.engine.url import make_url

        url = make_url(DATABASE_URL)
        host = url.host or "localhost"
        port = f":{url.port}" if url.port else ""
        db = url.database or "—"
        return f"{url.drivername} · {host}{port}/{db}"
    except Exception:
        parsed = urlparse(DATABASE_URL)
        host = parsed.hostname or "—"
        port = f":{parsed.port}" if parsed.port else ""
        path = (parsed.path or "").lstrip("/") or "—"
        scheme = (parsed.scheme or "db").split("+")[0]
        return f"{scheme} · {host}{port}/{path}"


def _in_docker() -> bool:
    return os.path.exists("/.dockerenv")


def _container_uptime_seconds() -> Optional[int]:
    if not _in_docker():
        return None
    try:
        clk_tck = os.sysconf("SC_CLK_TCK")
        with open("/proc/uptime", encoding="utf-8") as f:
            system_uptime = float(f.read().split()[0])
        with open("/proc/1/stat", encoding="utf-8") as f:
            starttime_ticks = int(f.read().split()[21])
        age = system_uptime - (starttime_ticks / clk_tck)
        return max(0, int(age))
    except (OSError, ValueError, IndexError):
        return None


def _dir_size_bytes(path: str, *, max_files: int = 5000) -> Optional[int]:
    if not path or not os.path.isdir(path):
        return None
    total = 0
    seen = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            seen += 1
            if seen > max_files:
                return total
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


def _bytes_to_mb(n: Optional[float]) -> str:
    if n is None:
        return "—"
    return f"{n / (1024 * 1024):.2f}"


def _pool_summary(session: Session) -> str:
    bind = session.get_bind()
    if not isinstance(bind, Engine):
        return "—"
    pool = bind.pool
    try:
        size = pool.size()
        checked_out = pool.checkedout()
        overflow = pool.overflow()
        return f"{checked_out}/{size}+{overflow}"
    except Exception:
        return "—"


def _postgres_extra(session: Session) -> dict[str, Any]:
    out: dict[str, Any] = {
        "db_size_bytes": None,
        "pg_version": "—",
        "sessions": "—",
        "alembic": "—",
    }
    try:
        out["db_size_bytes"] = session.execute(
            text("SELECT pg_database_size(current_database())")
        ).scalar()
    except Exception:
        pass
    try:
        ver = session.execute(text("SHOW server_version")).scalar()
        out["pg_version"] = str(ver) if ver else "—"
    except Exception:
        pass
    try:
        active = session.execute(
            text(
                "SELECT count(*) FROM pg_stat_activity "
                "WHERE datname = current_database() AND pid <> pg_backend_pid()"
            )
        ).scalar()
        max_conn = session.execute(text("SHOW max_connections")).scalar()
        out["sessions"] = f"{int(active or 0)}/{max_conn or '—'}"
    except Exception:
        pass
    try:
        rev = session.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar()
        out["alembic"] = str(rev) if rev else "—"
    except Exception:
        pass
    return out


def _db_speed_probe_html(session: Session) -> tuple[str, dict[str, Any]]:
    global _db_probe_peak_total_ms, _db_probe_peak_epoch

    probes = [
        ("ping", "SELECT 1"),
        ("users", "SELECT COUNT(*) FROM users"),
        ("tasks", "SELECT COUNT(*) FROM tasks"),
        ("team_tasks", "SELECT COUNT(*) FROM team_tasks"),
        ("files", "SELECT COUNT(*) FROM files"),
    ]
    label_ru = {
        "ping": "проверка связи",
        "users": "таблица users",
        "tasks": "таблица tasks",
        "team_tasks": "таблица team_tasks",
        "files": "таблица files",
    }

    rows_ms: list[tuple[str, float]] = []
    probe_counts: dict[str, int] = {}
    total_ms = 0.0
    for key, sql in probes:
        t0 = time.perf_counter()
        val = session.execute(text(sql)).scalar()
        ms = (time.perf_counter() - t0) * 1000
        rows_ms.append((key, ms))
        total_ms += ms
        if key != "ping" and val is not None:
            try:
                probe_counts[key] = int(val)
            except (TypeError, ValueError):
                pass

    nu = probe_counts.get("users", 0)
    nt = probe_counts.get("tasks", 0)
    ntt = probe_counts.get("team_tasks", 0)
    tasks_total = nt + ntt

    with _db_probe_lock:
        if total_ms > _db_probe_peak_total_ms:
            _db_probe_peak_total_ms = total_ms
            _db_probe_peak_epoch = time.time()
        peak_total = _db_probe_peak_total_ms
        peak_when = _db_probe_peak_epoch

    if total_ms < 12.0:
        tier = "⚡ Отклик: лёгкий"
    elif total_ms < 40.0:
        tier = "✅ Отклик: в норме"
    elif total_ms < 150.0:
        tier = "🟡 Отклик: заметная задержка"
    else:
        tier = "🔴 Отклик: тяжёлый"

    w = 24
    pre_lines = [f"{label_ru.get(key, key):<{w}}{ms:>8.2f} ms" for key, ms in rows_ms]
    pre_lines.append("─" * (w + 10))
    pre_lines.append(f"{'итого (сумма шагов)':<{w}}{total_ms:>8.2f} ms")
    pre_body = html.escape("\n".join(pre_lines))

    peak_date = ""
    if peak_when:
        peak_date = time.strftime("%d.%m.%Y %H:%M", time.localtime(peak_when))

    load_score = _combined_db_load_0_100(total_ms, peak_total, nu, tasks_total)
    lat_s = _latency_load_score_0_100(max(total_ms, peak_total))
    vol_s = _volume_load_score_0_100(nu, tasks_total)
    cells = 10
    filled = min(cells, max(0, (load_score * cells + 99) // 100))
    bar_mini = "▓" * filled + "░" * (cells - filled)
    pct = min(100, max(0, int(load_score)))

    if load_score < 70:
        zone = "🟢 Зона: норма (&lt;70)"
    elif load_score < 90:
        zone = "🟡 Зона: внимание (70–89)"
    else:
        zone = "🔴 Зона: риск (90+)"

    scale_block = (
        "\n<b>📈 Нагрузка 0–100</b>\n"
        f"<code>{load_score}</code>/<code>100</code> (~{pct}%) · "
        f"задержка <code>{lat_s}</code> · объём <code>{vol_s}</code> → <code>max</code>\n"
        f"<pre>{html.escape(bar_mini)}</pre>"
        f"<code>▓</code> <code>{filled}</code>/<code>{cells}</code>\n"
        f"{zone}"
    )

    pg_extra = _postgres_extra(session) if _is_postgres(session) else {}
    pool_disp = _pool_summary(session)

    extra_lines: list[str] = []
    if _is_postgres(session):
        db_mb = _bytes_to_mb(pg_extra.get("db_size_bytes"))
        extra_lines.append(
            f"<code>размер БД</code> <code>{db_mb}</code> MB · "
            f"<code>PG</code> <code>{html.escape(str(pg_extra.get('pg_version', '—')))}</code>"
        )
        extra_lines.append(
            f"<code>сессии</code> <code>{html.escape(str(pg_extra.get('sessions', '—')))}</code> · "
            f"<code>пул</code> <code>{html.escape(pool_disp)}</code>"
        )
    else:
        sqlite_bytes = (
            os.path.getsize(DATABASE_PATH) if os.path.exists(DATABASE_PATH) else None
        )
        extra_lines.append(
            f"<code>файл SQLite</code> <code>{_bytes_to_mb(sqlite_bytes)}</code> MB · "
            f"<i>локальный режим</i>"
        )

    metrics: dict[str, Any] = {
        "total_ms": total_ms,
        "peak_total": peak_total,
        "nu": nu,
        "tasks_total": tasks_total,
        "load_score": load_score,
        "pg_extra": pg_extra,
    }

    title = "📊 <b>PostgreSQL</b>" if _is_postgres(session) else "📊 <b>База данных</b>"
    block = (
        f"{title} <i>(замер при открытии)</i>\n"
        f"<pre>{pre_body}</pre>\n"
        "<b>Сводка</b>\n"
        + "\n".join(extra_lines)
        + "\n"
        f"<code>сумма</code> <code>{total_ms:.2f}</code> ms · "
        f"<code>пик</code> <code>{peak_total:.2f}</code> ms"
        + (f" · <i>{html.escape(peak_date)}</i>" if peak_date else "")
        + "\n"
        f"{tier}\n"
        + scale_block
        + "\n<i>Пик — по открытиям этого экрана с запуска процесса.</i>"
    )
    return block, metrics


def _data_inventory_html(session: Session, db_probe: dict[str, Any]) -> str:
    nu = db_probe.get("nu")
    tasks_total = db_probe.get("tasks_total")
    if nu is None or tasks_total is None:
        nu = session.query(User).count()
        nt = session.query(Task).count()
        ntt = session.query(TeamTask).count()
        tasks_total = nt + ntt
    else:
        nt = session.query(Task).count()
        ntt = session.query(TeamTask).count()

    ns = session.query(Subject).count()
    nteams = session.query(Team).count()
    nf_meta = session.query(File).count()
    n_assoc = session.execute(text("SELECT COUNT(*) FROM user_team_association")).scalar() or 0

    inv_raw = "\n".join(
        [
            f"{'пользователи':<14} {nu}",
            f"{'предметы':<14} {ns}",
            f"{'работы':<14} {nt} + команд. {ntt} = {tasks_total}",
            f"{'бригады':<14} {nteams}",
            f"{'связи бригад':<14} {n_assoc}",
            f"{'файлы (записи)':<14} {nf_meta}",
        ]
    )

    alembic_line = ""
    if _is_postgres(session):
        alembic = (db_probe.get("pg_extra") or {}).get("alembic", "—")
        alembic_line = f"\n<code>миграция</code> <code>{html.escape(str(alembic))}</code>"

    total_ms = float(db_probe.get("total_ms") or 0.0)
    peak_ms = float(db_probe.get("peak_total") or 0.0)
    load_score = int(db_probe.get("load_score") or 0)

    return (
        "📦 <b>Данные</b>\n"
        f"<pre>{html.escape(inv_raw)}</pre>"
        f"{alembic_line}\n"
        f"<i>замер</i> <code>{total_ms:.2f}</code> ms · "
        f"<i>пик</i> <code>{peak_ms:.2f}</code> · "
        f"<i>балл</i> <code>{load_score}</code>/100"
    )


def _docker_infra_html() -> str:
    docker = _in_docker()
    hostname = socket.gethostname()
    version = _app_version_display()
    env_label = APP_ENV if APP_ENV in ("production", "development") else APP_ENV

    try:
        disk = os.statvfs(PROJECT_ROOT)
        free_gb = (disk.f_bavail * disk.f_frsize) / (1024**3)
        total_gb = (disk.f_blocks * disk.f_frsize) / (1024**3)
        disk_line = f"свободно {free_gb:.1f} / {total_gb:.1f} GB"
    except (OSError, AttributeError):
        try:
            import shutil

            usage = shutil.disk_usage(PROJECT_ROOT)
            free_gb = usage.free / (1024**3)
            total_gb = usage.total / (1024**3)
            disk_line = f"свободно {free_gb:.1f} / {total_gb:.1f} GB"
        except OSError:
            disk_line = "—"

    uploads_bytes = _dir_size_bytes(UPLOADS_DIR)
    uploads_line = (
        f"{'uploads':<12} {_bytes_to_mb(uploads_bytes)} MB"
        if uploads_bytes is not None
        else f"{'uploads':<12} —"
    )

    container_uptime = _container_uptime_seconds()
    container_line = (
        _format_uptime(container_uptime) if container_uptime is not None else "—"
    )

    pre_raw = "\n".join(
        [
            f"{'docker':<12} {'да' if docker else 'нет'}",
            f"{'hostname':<12} {hostname[:28]}",
            f"{'образ':<12} {version[:28]}",
            f"{'контейнер':<12} {container_line}",
            uploads_line,
            f"{'диск (корень)':<12} {disk_line[:28]}",
        ]
    )

    return (
        "🐳 <b>Docker / инфраструктура</b>\n"
        f"<pre>{html.escape(pre_raw)}</pre>\n"
        f"<code>режим</code> <code>{html.escape(env_label)}</code>"
    )


def _header_html(bot_start_time: float, session: Session) -> str:
    bot_uptime = int(time.time() - bot_start_time)
    container_uptime = _container_uptime_seconds()
    version = _app_version_display()
    env_short = "prod" if APP_ENV == "production" else "dev"
    db_label = _safe_db_url_label()

    lines = [
        f"{'бот':<14} {_format_uptime(bot_uptime)}",
    ]
    if container_uptime is not None:
        lines.append(f"{'контейнер':<14} {_format_uptime(container_uptime)}")
    lines.extend(
        [
            f"{'версия':<14} {version[:24]}",
            f"{'админов':<14} {len(ADMIN_IDS)}",
            f"{'режим':<14} {env_short}",
            f"{'БД':<14} {db_label[:40]}",
        ]
    )
    return f"<pre>{html.escape(chr(10).join(lines))}</pre>"


def build_admin_system_info_html(session: Session, bot_start_time: float) -> str:
    """Полный HTML экрана «Системная информация»."""
    perf_block, db_probe = _db_speed_probe_html(session)
    data_block = _data_inventory_html(session, db_probe)
    docker_block = _docker_infra_html()

    return (
        "💻 <b>Системная информация</b>\n"
        + _header_html(bot_start_time, session)
        + "\n\n"
        + perf_block
        + "\n\n"
        + data_block
        + "\n\n"
        + docker_block
    )
