import html
import time
import asyncio
import os
from threading import Lock
import json
import subprocess
from typing import List, Optional
from collections import Counter
from datetime import datetime, timedelta, timezone
from aiogram import F, Router, types
from aiogram.enums import ContentType
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.exceptions import TelegramBadRequest
from sqlalchemy import func, text

from models import (
    SessionLocal,
    User,
    Subject,
    Task,
    Team,
    TeamTask,
    File,
    BroadcastCampaign,
    BroadcastPollInstance,
    PollVote,
    BroadcastPinSettings,
    BroadcastPinLog,
    user_team_association,
)
from config import ADMIN_IDS, DATABASE_PATH
import logging
from bot import bot
from main_menu_tracking import clear_main_menu_message_id
from msk_time import MSK, format_datetime_msk, poll_question_with_msk_note

router = Router()
logger = logging.getLogger(__name__)

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LOG_PATH = os.path.join(_PROJECT_ROOT, "bot.log")
_WEEKDAY_RU = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")


def _git_revision_short() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=_PROJECT_ROOT,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
        return out.decode().strip()
    except Exception:
        return "—"


def _latency_load_score_0_100(ms: float) -> int:
    """Оценка 0–100 по суммарной задержке замера; ~70 — заметное замедление, ~100 — очень тяжёлый отклик."""
    if ms <= 10:
        return int(min(69, ms * 3.8))
    if ms <= 45:
        return int(38 + (ms - 10) * (32 / 35))
    if ms <= 110:
        return int(70 + (ms - 45) * (30 / 65))
    return 100


def _volume_load_score_0_100(nu: int, tasks_total: int) -> int:
    """Оценка по объёму строк (пользователи и все работы)."""
    u = (nu / 2800.0) * 100 if nu else 0.0
    t = (tasks_total / 70000.0) * 100 if tasks_total else 0.0
    return int(min(100, max(u, t)))


def _combined_db_load_0_100(probe_ms: float, peak_ms: float, nu: int, tasks_total: int) -> int:
    """Итог: хуже из «задержка» и «объём» (max), по задержке берётся max(текущий замер, пик)."""
    ms = max(probe_ms, peak_ms)
    return min(100, max(_latency_load_score_0_100(ms), _volume_load_score_0_100(nu, tasks_total)))


def _sqlite_speed_probe_html(session) -> tuple[str, dict]:
    """
    Красивый блок: микро-замер латентности SQLite при открытии экрана, busy_timeout,
    пик суммы шагов с момента запуска бота (обновляется при каждом открытии админом этого экрана).
    Возвращает (HTML, словарь метрик для блока PostgreSQL).
    """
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

    try:
        busy_raw = session.execute(text("PRAGMA busy_timeout")).scalar()
        busy_disp = str(int(busy_raw)) if busy_raw is not None else "—"
    except Exception:
        busy_disp = "—"

    if total_ms < 12.0:
        tier = "⚡ Отклик: лёгкий"
    elif total_ms < 40.0:
        tier = "✅ Отклик: в норме"
    elif total_ms < 150.0:
        tier = "🟡 Отклик: заметная задержка"
    else:
        tier = "🔴 Отклик: тяжёлый"

    w = 24
    pre_lines = []
    for key, ms in rows_ms:
        lab = label_ru.get(key, key)
        pre_lines.append(f"{lab:<{w}}{ms:>8.2f} ms")
    pre_lines.append("─" * (w + 10))
    pre_lines.append(f"{'итого (сумма шагов)':<{w}}{total_ms:>8.2f} ms")
    pre_body = html.escape("\n".join(pre_lines))

    peak_date = ""
    if peak_when:
        peak_date = datetime.fromtimestamp(peak_when).strftime("%d.%m.%Y %H:%M")

    load_score = _combined_db_load_0_100(total_ms, peak_total, nu, tasks_total)
    lat_s = _latency_load_score_0_100(max(total_ms, peak_total))
    vol_s = _volume_load_score_0_100(nu, tasks_total)
    # 10 клеток: «доля» балла с округлением вверх, чтобы малые значения (1–10) не давали пустую полосу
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
        f"<code>▓</code> <code>{filled}</code>/<code>{cells}</code> (шаг 10%, округл. вверх)\n"
        f"{zone}\n"
        "<code>0–69</code> · <code>70–89</code> · <code>90–100</code>"
    )

    metrics = {
        "total_ms": total_ms,
        "peak_total": peak_total,
        "peak_when": peak_when,
        "load_score": load_score,
        "nu": nu,
        "tasks_total": tasks_total,
        "busy_disp": busy_disp,
    }

    return (
        "📊 <b>SQLite</b> <i>(замер при открытии)</i>\n"
        f"<pre>{pre_body}</pre>\n"
        "<b>Сводка</b>\n"
        f"<code>busy_timeout</code> <code>{html.escape(busy_disp)}</code> ms\n"
        f"<code>сумма</code> <code>{total_ms:.2f}</code> ms · <code>пик</code> <code>{peak_total:.2f}</code> ms"
        + (f" · <i>{html.escape(peak_date)}</i>" if peak_date else "")
        + "\n"
        f"{tier}\n"
        + scale_block
        + "\n<i>Пик — только по открытиям этого экрана.</i>",
        metrics,
    )


def _postgres_migration_readiness_html(session, db_probe: dict) -> str:
    """Объём данных в БД и ориентир по PostgreSQL с привязкой к цифрам этого экрана."""
    nu = session.query(User).count()
    ns = session.query(Subject).count()
    nt = session.query(Task).count()
    ntt = session.query(TeamTask).count()
    nteams = session.query(Team).count()
    nf_meta = session.query(File).count()
    n_assoc = session.execute(text("SELECT COUNT(*) FROM user_team_association")).scalar() or 0
    tasks_total = nt + ntt

    total_ms = float(db_probe.get("total_ms") or 0.0)
    peak_ms = float(db_probe.get("peak_total") or 0.0)
    load_score = int(db_probe.get("load_score") or 0)
    busy_disp = str(db_probe.get("busy_disp") or "—")

    try:
        row = session.execute(text("PRAGMA journal_mode")).fetchone()
        journal_mode = (row[0] if row else None) or "—"
    except Exception:
        journal_mode = "—"

    if nu > 3000 or tasks_total > 80000:
        verdict = "🟠 Много данных — при конкурирующих записях разумно заранее планировать PostgreSQL."
    elif nu > 400 or tasks_total > 8000:
        verdict = "🟡 Средний объём — при росте нагрузки ориентируйтесь на пороги ниже."
    else:
        verdict = "🟢 Мало данных — при «зелёных» цифрах ниже SQLite обычно достаточно."

    jm = html.escape(str(journal_mode))
    busy_esc = html.escape(busy_disp)

    when_lines = [
        "<b>Ориентиры PostgreSQL</b> <i>(логов сервера в боте нет)</i>",
        "",
        "<b>Замер</b>",
        f"<code>{total_ms:.2f}</code> ms · пик <code>{peak_ms:.2f}</code> · "
        f"<code>busy_timeout</code> <code>{busy_esc}</code>\n"
        "сумма: <code>&lt;12</code> ок · <code>12–40</code> норма · "
        "<code>40–150</code> осторожно · <code>≥150</code> → Postgres",
        "",
        "<b>Балл</b>",
        f"<code>{load_score}</code>/100 · <code>≥70</code> контроль · <code>≥90</code> Postgres в приоритете",
        "",
        "<b>Объём ↔ шкала</b>",
        "пороги <code>400</code>/<code>8000</code>, верх <code>3000</code>/<code>80000</code> · "
        f"факт <code>{nu}</code> / <code>{tasks_total}</code>",
        "",
        f"<i>{verdict}</i>",
    ]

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
    inv_pre = html.escape(inv_raw)

    return (
        "🗄 <b>PostgreSQL</b>\n"
        f"<pre>{inv_pre}</pre>\n"
        f"<code>journal_mode</code> <code>{jm}</code>\n\n"
        + "\n".join(when_lines)
    )


def _active_user_internal_ids(session, since: datetime) -> set:
    """Оценка активных пользователей: файлы, работы, командные работы, голоса в опросах."""
    ids: set[int] = set()
    for (uid,) in session.query(File.uploaded_by).filter(File.uploaded_at >= since).distinct():
        if uid is not None:
            ids.add(uid)
    for (uid,) in session.query(Task.user_id).filter(Task.created_at >= since).distinct():
        if uid is not None:
            ids.add(uid)
    for (uid,) in session.query(TeamTask.created_by).filter(TeamTask.created_at >= since).distinct():
        if uid is not None:
            ids.add(uid)
    tgs = [
        x[0]
        for x in session.query(PollVote.voter_telegram_id)
        .filter(PollVote.updated_at >= since)
        .distinct()
        .all()
    ]
    if tgs:
        for (uid,) in session.query(User.id).filter(User.telegram_id.in_(tgs)).all():
            ids.add(uid)
    return ids


def _split_long_stats_message(text: str, max_chunk: int = 3900) -> list[str]:
    """Разбить длинный HTML-отчёт по границам строк, чтобы уложиться в лимит Telegram (~4096)."""
    if len(text) <= max_chunk:
        return [text]
    out: list[str] = []
    rest = text
    while rest:
        if len(rest) <= max_chunk:
            out.append(rest)
            break
        cut = rest.rfind("\n\n", 0, max_chunk)
        if cut < max_chunk // 2:
            cut = rest.rfind("\n", 0, max_chunk)
        if cut < max_chunk // 2:
            cut = max_chunk
        out.append(rest[:cut])
        rest = rest[cut:].lstrip("\n")
    return out


def _build_extended_stats_html(session) -> str:
    """Расширенная статистика: срез по данным БД, честные оценки там, где нет отдельных логов."""
    now = datetime.utcnow()
    d1 = now - timedelta(days=1)
    d7 = now - timedelta(days=7)
    d30 = now - timedelta(days=30)
    d90 = now - timedelta(days=90)

    lines: list[str] = []

    # --- Общие запросы (используются в нескольких блоках) ---
    nu7 = session.query(User).filter(User.created_at >= d7).count()
    nu30 = session.query(User).filter(User.created_at >= d30).count()
    dau = len(_active_user_internal_ids(session, d1))
    wau = len(_active_user_internal_ids(session, d7))
    mau = len(_active_user_internal_ids(session, d30))

    total_users = session.query(User).count()
    blocked = session.query(User).filter_by(is_blocked=True).count()
    unblocked = total_users - blocked

    task_max = dict(session.query(Task.user_id, func.max(Task.created_at)).group_by(Task.user_id).all())
    file_max = dict(session.query(File.uploaded_by, func.max(File.uploaded_at)).group_by(File.uploaded_by).all())
    vote_max_tg = dict(
        session.query(PollVote.voter_telegram_id, func.max(PollVote.updated_at))
        .group_by(PollVote.voter_telegram_id)
        .all()
    )

    inactive = 0
    for u in session.query(User).filter_by(is_blocked=False).all():
        parts = []
        if u.id in task_max and task_max[u.id]:
            parts.append(task_max[u.id])
        if u.id in file_max and file_max[u.id]:
            parts.append(file_max[u.id])
        if u.telegram_id in vote_max_tg and vote_max_tg[u.telegram_id]:
            parts.append(vote_max_tg[u.telegram_id])
        last_act = max(parts) if parts else None
        if last_act is None or last_act < d30:
            inactive += 1

    hours = Counter()
    wdays = Counter()
    for (dt,) in session.query(Task.created_at).filter(Task.created_at >= d90).all():
        if dt:
            hours[dt.hour] += 1
            wdays[dt.weekday()] += 1
    for (dt,) in session.query(File.uploaded_at).filter(File.uploaded_at >= d90).all():
        if dt:
            hours[dt.hour] += 1
            wdays[dt.weekday()] += 1

    if hours:
        top_h = hours.most_common(3)
        h_s = ", ".join(f"{h}:00 — {c}" for h, c in top_h)
    else:
        h_s = "—"
    if wdays:
        top_d = wdays.most_common(3)
        d_s = ", ".join(f"{_WEEKDAY_RU[d]} — {c}" for d, c in top_d)
    else:
        d_s = "—"

    tc = dict(session.query(Task.status, func.count(Task.id)).group_by(Task.status).all())
    ttot = sum(tc.values()) or 1
    ttc = dict(session.query(TeamTask.status, func.count(TeamTask.id)).group_by(TeamTask.status).all())
    ttot2 = sum(ttc.values()) or 1

    bytes_sum = session.query(func.coalesce(func.sum(func.coalesce(File.file_size, 0)), 0)).scalar()
    if bytes_sum is None:
        bytes_sum = 0

    mem_subq = (
        session.query(
            user_team_association.c.team_id,
            func.count(user_team_association.c.user_id).label("mc"),
        )
        .group_by(user_team_association.c.team_id)
        .subquery()
    )
    avg_sz = session.query(func.avg(mem_subq.c.mc)).scalar()
    avg_sz_f = float(avg_sz) if avg_sz is not None else 0.0
    open_tt = session.query(TeamTask).filter(TeamTask.status.in_(("not_done", "not_submitted"))).count()

    n_subjects = session.query(Subject).count()
    n_tasks = session.query(Task).count()
    n_team_tasks_total = session.query(TeamTask).count()
    n_files_total = session.query(File).count()
    n_teams_total = session.query(Team).count()
    n_broadcasts_total = session.query(BroadcastCampaign).count()

    webapp_ever = session.query(User).filter(User.webapp_last_seen_at.isnot(None)).count()
    webapp_7d = session.query(User).filter(User.webapp_last_seen_at >= d7).count()
    webapp_30d = session.query(User).filter(User.webapp_last_seen_at >= d30).count()
    never_web = session.query(User).filter(User.webapp_last_seen_at.is_(None)).count()

    # ----- Отчёт: понятные названия, блоки по разделам -----
    lines.append("📑 <b>Расширенная статистика</b>")
    lines.append(
        "📍 <b>Где смотреть:</b> команда <code>/admin</code> → кнопка «📊 Статистика» → "
        "«📑 Расширенная статистика»."
    )
    lines.append(
        "<i>Источник данных — база SQLite бота. Это не встроенная аналитика Telegram "
        "и не счётчики сайта извне.</i>"
    )

    lines.append("")
    lines.append("🕐 <b>Срез отчёта</b>")
    msk_now = (now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now).astimezone(MSK)
    lines.append(f"• Дата по Москве: <b>{msk_now.strftime('%d.%m.%Y')}</b>")
    lines.append(f"• Время по Москве: <b>{msk_now.strftime('%H:%M')}</b> МСК")

    lines.append("")
    lines.append("👤 <b>Пользователи</b>")
    lines.append(f"• Всего пользователей: <b>{total_users}</b>")
    lines.append(f"• Активные (ботом пользуются, не заблокировали): <b>{unblocked}</b>")
    lines.append(f"• Не активные (заблокировали бота): <b>{blocked}</b>")
    lines.append(f"• Новые за 7 дней: <b>{nu7}</b>")
    lines.append(f"• Новые за 30 дней: <b>{nu30}</b>")

    lines.append("")
    lines.append("🤖 <b>Активность в Telegram-боте</b>")
    lines.append(f"• За последние сутки: <b>{dau}</b> человек")
    lines.append(f"• За последние 7 дней: <b>{wau}</b> человек")
    lines.append(f"• За последние 30 дней: <b>{mau}</b> человек")
    lines.append(
        f"• Среди тех, кто не блокировал бота, без таких действий уже больше 30 дней: <b>{inactive}</b> человек"
    )

    lines.append("")
    lines.append("🌐 <b>Веб (сайт / приложение)</b>")
    lines.append(f"• Хотя бы раз обращались к веб-API: <b>{webapp_ever}</b> человек")
    lines.append(f"• Активность за последние 7 дней: <b>{webapp_7d}</b> человек")
    lines.append(f"• Активность за последние 30 дней: <b>{webapp_30d}</b> человек")
    lines.append(f"• Веб-API по нашим данным не использовали: <b>{never_web}</b> человек")

    lines.append("")
    lines.append("📚 <b>Сколько всего данных в системе</b>")
    lines.append(f"• Предметов: <b>{n_subjects}</b>")
    lines.append(f"• Индивидуальных заданий: <b>{n_tasks}</b>")
    lines.append(f"• Командных заданий: <b>{n_team_tasks_total}</b>")
    lines.append(f"• Загруженных файлов (записей): <b>{n_files_total}</b>")
    lines.append(f"• Бригад: <b>{n_teams_total}</b>")
    lines.append(f"• Рассылок (кампаний): <b>{n_broadcasts_total}</b>")

    camps = session.query(BroadcastCampaign).order_by(BroadcastCampaign.created_at.desc()).limit(8).all()
    lines.append("")
    lines.append("📮 <b>Рассылки — последние 8 кампаний</b>")
    lines.append("<i>«Успешно» — сколько сообщений реально ушло в Telegram без ошибки отправки.</i>")
    if camps:
        for c in camps:
            tot = c.sent_ok + c.sent_fail
            pct = int(100 * c.sent_ok / tot) if tot else 0
            kind_ru = "опрос" if c.kind == "poll" else "текст"
            lines.append(
                f"• Кампания №{c.id} ({kind_ru}): успешно <b>{c.sent_ok}</b> из <b>{tot}</b> "
                f"(<b>{pct}%</b>)"
            )
    else:
        lines.append("• Кампаний пока нет.")

    lines.append("")
    lines.append("📝 <b>Индивидуальные задания — по статусам</b>")
    for st, label in (
        ("not_done", "Не выполнено"),
        ("not_submitted", "Не сдано"),
        ("submitted", "Сдано"),
    ):
        n = tc.get(st, 0)
        lines.append(f"• {label}: <b>{n}</b> ({round(100 * n / ttot, 1)}%)")

    lines.append("")
    lines.append("🤝 <b>Командные задания — по статусам</b>")
    for st, label in (
        ("not_done", "Не выполнено"),
        ("not_submitted", "Не сдано"),
        ("submitted", "Сдано"),
    ):
        n = ttc.get(st, 0)
        lines.append(f"• {label}: <b>{n}</b> ({round(100 * n / ttot2, 1)}%)")

    lines.append("")
    lines.append("📎 <b>Файлы</b>")
    lines.append(
        f"• Суммарный размер всех файлов (сумма полей размера по всем записям): "
        f"<b>{bytes_sum / (1024 * 1024):.2f}</b> МБ"
    )

    lines.append("")
    lines.append("🛡️ <b>Бригады</b>")
    lines.append(f"• В среднем человек в одной бригаде: <b>{avg_sz_f:.1f}</b>")
    lines.append(
        f"• Командных заданий в работе (статусы «не выполнено» или «не сдано»): <b>{open_tt}</b>"
    )

    lines.append("")
    lines.append("📈 <b>Когда чаще всего создают задания и грузят файлы</b>")
    lines.append("<i>Учитываются только последние 90 дней, индивидуальные задания и файлы.</i>")
    lines.append(f"• Три самых активных часа суток: {h_s}")
    lines.append(f"• Три самых активных дня недели: {d_s}")

    lines.append("")
    lines.append("🔢 <b>Снимок таблиц (число строк)</b>")
    lines.append(f"• Пользователи: <b>{total_users}</b>")
    lines.append(f"• Индивидуальные задания: <b>{n_tasks}</b>")
    lines.append(f"• Командные задания: <b>{n_team_tasks_total}</b>")
    lines.append(f"• Файлы: <b>{n_files_total}</b>")
    lines.append(f"• Рассылки: <b>{n_broadcasts_total}</b>")

    return "\n".join(lines)


def _clamp_db_text(value: Optional[str], max_len: int) -> Optional[str]:
    """Усечь строку под лимит колонки БД (чтобы commit не падал на длинном описании)."""
    if value is None:
        return None
    if len(value) <= max_len:
        return value
    return value[: max_len - 1] + "…"


# Проверка прав администратора
def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS

# Время запуска (будет установлено из main.py)
start_time = time.time()

# Замеры SQLite при открытии «Системная информация» (пик — максимум суммы шагов с запуска процесса)
_db_probe_lock = Lock()
_db_probe_peak_total_ms: float = 0.0
_db_probe_peak_epoch: float = 0.0

# Состояния для рассылки
class BroadcastStates(StatesGroup):
    waiting_for_message = State()
    waiting_for_user_id = State()
    waiting_for_pin_text = State()
    waiting_for_pin_duration = State()


class AdminUserLookupStates(StatesGroup):
    waiting_for_username = State()


def _nav_back_and_home_row() -> List[InlineKeyboardButton]:
    return [
        InlineKeyboardButton(text="◀️ Назад", callback_data="admin_users"),
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
    ]


def get_admin_user_lookup_prompt_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура запроса username (назад + главное в одной строке)."""
    return InlineKeyboardMarkup(inline_keyboard=[_nav_back_and_home_row()])


def get_admin_user_lookup_result_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            _nav_back_and_home_row(),
            [InlineKeyboardButton(text="🔍 Другой поиск", callback_data="admin_user_lookup_start")],
        ]
    )


def _normalize_user_lookup_query(text: str) -> str:
    t = (text or "").strip()
    if t.startswith("@"):
        t = t[1:]
    return t.strip()


def _format_admin_user_found_card(session, user: User) -> str:
    tasks_n = session.query(Task).filter_by(user_id=user.id).count()
    team_tasks_n = session.query(TeamTask).filter_by(created_by=user.id).count()
    files_n = session.query(File).filter_by(uploaded_by=user.id).count()
    subjects_n = len(user.subjects)
    teams_n = len(user.teams)
    votes_n = session.query(PollVote).filter_by(voter_telegram_id=user.telegram_id).count()
    status = "🔴 заблокирован в боте" if user.is_blocked else "🟢 не заблокирован"
    uname_line = f"@{html.escape(user.username)}" if user.username else "в профиле не указан"
    tlink = f'<a href="tg://user?id={user.telegram_id}">Открыть профиль (tg://user)</a>'
    lines = [
        "✅ <b>Пользователь найден в базе бота</b>",
        "",
        f"👤 Username в БД: {uname_line}",
        f"🆔 Telegram ID: <code>{user.telegram_id}</code>",
        f"📌 Статус: {status}",
        "",
        "🔗 <b>Ссылка</b>",
        tlink,
    ]
    if user.username:
        u = user.username.strip()
        lines.append(f'<a href="https://t.me/{html.escape(u)}">t.me/{html.escape(u)}</a>')
    lines.extend(
        [
            "",
            "📊 <b>Краткая статистика</b>",
            f"· индивидуальных работ: {tasks_n}",
            f"· создано командных работ: {team_tasks_n}",
            f"· бригад (участие): {teams_n}",
            f"· предметов: {subjects_n}",
            f"· загружено файлов: {files_n}",
            f"· голосов в рассылочных опросах: {votes_n}",
        ]
    )
    if user.created_at:
        lines.append(f"· дата регистрации в боте (оценка): {format_datetime_msk(user.created_at)}")
    return "\n".join(lines)


async def _broadcast_deliver_to_chat(
    target_chat_id: int,
    source: types.Message,
    reply_markup: InlineKeyboardMarkup,
) -> types.Message:
    """
    Доставка рассылки одному чату.
    Опросы — send_poll; для сбора голосов is_anonymous=False (иначе Telegram не шлёт poll_answer).
    Остальное — copy_message. Возвращает отправленное сообщение (для журнала poll_id).
    """
    if source.poll is not None:
        p = source.poll
        options = [opt.text for opt in p.options]
        payload: dict = {
            "chat_id": target_chat_id,
            "question": poll_question_with_msk_note(p.question, p),
            "options": options,
            "reply_markup": reply_markup,
            # Сбор голосов в аналитике: только неанонимный опрос
            "is_anonymous": False,
        }
        if p.type is not None:
            payload["type"] = p.type
        if p.allows_multiple_answers is not None:
            payload["allows_multiple_answers"] = p.allows_multiple_answers
        if p.type == "quiz" and p.correct_option_id is not None:
            payload["correct_option_id"] = p.correct_option_id
        if getattr(p, "explanation", None):
            payload["explanation"] = p.explanation
        if p.open_period is not None:
            payload["open_period"] = p.open_period
        if p.close_date is not None:
            payload["close_date"] = p.close_date
        if p.is_closed:
            payload["is_closed"] = True
        return await bot.send_poll(**payload)

    return await bot.copy_message(
        chat_id=target_chat_id,
        from_chat_id=source.chat.id,
        message_id=source.message_id,
        reply_markup=reply_markup,
    )


_BROADCAST_PIN_DATA_KEYS = ("broadcast_pin_enabled", "broadcast_pin_custom_text", "broadcast_pin_ttl_sec")


async def _clear_broadcast_fsm_keep_pin(state: FSMContext) -> None:
    """Сбросить FSM рассылки, но сохранить настройки закрепа для следующих отправок."""
    data = await state.get_data()
    snap = {k: data[k] for k in _BROADCAST_PIN_DATA_KEYS if k in data}
    await state.clear()
    if snap:
        await state.update_data(**snap)


def _telegram_err_text(exc: Exception) -> str:
    s = str(exc).strip()
    return s[:400] if s else type(exc).__name__


async def _maybe_pin_broadcast_message(chat_id: int, sent: types.Message, do_pin: bool) -> Optional[str]:
    """Закрепить доставленное сообщение у получателя. None — успех, иначе текст ошибки."""
    if not do_pin:
        return None
    mid = getattr(sent, "message_id", None)
    if mid is None:
        return "нет message_id у сообщения"
    kwargs: dict = {
        "chat_id": chat_id,
        "message_id": mid,
        "disable_notification": True,
    }
    tid = getattr(sent, "message_thread_id", None)
    if tid is not None:
        kwargs["message_thread_id"] = tid
    last_err = "неизвестная ошибка"
    for attempt in range(2):
        try:
            await bot.pin_chat_message(**kwargs)
            return None
        except TelegramBadRequest as e:
            last_err = _telegram_err_text(e)
            logger.warning(
                "Рассылка: pin_chat_message chat_id=%s msg_id=%s attempt=%s: %s",
                chat_id,
                mid,
                attempt + 1,
                e,
            )
            if attempt == 0:
                await asyncio.sleep(0.12)
    return last_err


async def _schedule_unpin_broadcast_message(chat_id: int, message_id: int, delay_sec: float) -> None:
    """Снять закрепление у получателя через delay_sec (бот сам закреплял)."""
    if delay_sec <= 0:
        return
    try:
        await asyncio.sleep(delay_sec)
        await bot.unpin_chat_message(chat_id=chat_id, message_id=message_id)
    except TelegramBadRequest as e:
        logger.debug("Авто-открепление рассылки chat=%s msg=%s: %s", chat_id, message_id, e)


async def _push_pin_text_to_recipient_chat(
    chat_id: int,
    text: str,
    ttl_sec: int,
    reply_markup: InlineKeyboardMarkup,
) -> tuple[bool, Optional[str]]:
    """Отправить текст закрепа в чат пользователя и закрепить. (успех, ошибка)."""
    trimmed = (text or "").strip()
    if not trimmed:
        return False, "пустой текст"
    try:
        pin_msg = await bot.send_message(
            chat_id=chat_id,
            text=trimmed[:4096],
            reply_markup=reply_markup,
        )
    except TelegramBadRequest as e:
        err = _telegram_err_text(e)
        logger.warning(
            "Закреп: не удалось отправить текст в chat_id=%s: %s",
            chat_id,
            e,
        )
        return False, err
    except Exception as e:
        logger.warning(
            "Закреп: не удалось отправить текст в chat_id=%s: %s",
            chat_id,
            e,
        )
        return False, _telegram_err_text(e)

    pin_err = await _maybe_pin_broadcast_message(chat_id, pin_msg, True)
    mid = getattr(pin_msg, "message_id", None)
    if pin_err is None and ttl_sec > 0 and mid is not None:
        asyncio.create_task(_schedule_unpin_broadcast_message(chat_id, mid, float(ttl_sec)))
    if pin_err is not None:
        return False, pin_err
    return True, None


async def _mass_pin_push_to_users_background(
    text: str,
    ttl_sec: int,
    reply_markup: InlineKeyboardMarkup,
    admin_chat_id: int,
    admin_thread_id: Optional[int],
) -> None:
    """Разослать закреп всем незаблокированным пользователям (включая админа в базе); итог — сообщение админу."""
    session = SessionLocal()
    try:
        users = session.query(User).filter_by(is_blocked=False).all()
    finally:
        session.close()

    n_total = len(users)
    ok = 0
    fail = 0
    sample: Optional[str] = None
    for u in users:
        uid = int(u.telegram_id)
        try:
            good, err = await _push_pin_text_to_recipient_chat(uid, text, ttl_sec, reply_markup)
        except Exception as e:
            good = False
            err = _telegram_err_text(e)
            logger.exception("Закреп: неожиданная ошибка для chat_id=%s", uid)
        if good:
            ok += 1
        else:
            fail += 1
            if sample is None and err:
                sample = err
        await asyncio.sleep(0.08)

    _append_broadcast_pin_log(text, ttl_sec, ok, fail)

    lines = [
        "<b>📌 Закреп у пользователей</b>",
        f"👥 Получателей в базе (не заблокировали бота): {n_total}",
        f"✅ Доставлено и закреплено: {ok}",
        f"⚠️ Не удалось: {fail}",
    ]
    if n_total == 0:
        lines.append(
            "\n<i>Нет активных пользователей в базе.</i>"
        )
    if sample:
        lines.append(f"\n<i>{html.escape(sample)}</i>")
    body = "\n".join(lines)
    summary_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")],
        ]
    )
    try:
        send_kw: dict = {
            "chat_id": admin_chat_id,
            "text": body,
            "parse_mode": "HTML",
            "reply_markup": summary_kb,
        }
        if admin_thread_id is not None:
            send_kw["message_thread_id"] = admin_thread_id
        await bot.send_message(**send_kw)
    except Exception:
        logger.exception("Не удалось отправить итог массового закрепа админу")


def _broadcast_pin_ttl_ru(ttl_sec: int) -> str:
    if ttl_sec <= 0:
        return "бессрочно"
    if ttl_sec == 3600:
        return "1 ч"
    if ttl_sec == 21600:
        return "6 ч"
    if ttl_sec == 86400:
        return "24 ч"
    return f"{ttl_sec // 3600} ч"


_BROADCAST_PIN_SETTINGS_ID = 1


def _load_broadcast_pin_settings_row() -> Optional[BroadcastPinSettings]:
    session = SessionLocal()
    try:
        return session.get(BroadcastPinSettings, _BROADCAST_PIN_SETTINGS_ID)
    finally:
        session.close()


def _persist_broadcast_pin_settings_to_db(enabled: bool, pin_text: Optional[str], ttl_sec: int) -> None:
    session = SessionLocal()
    try:
        row = session.get(BroadcastPinSettings, _BROADCAST_PIN_SETTINGS_ID)
        if row is None:
            row = BroadcastPinSettings(id=_BROADCAST_PIN_SETTINGS_ID)
        row.enabled = bool(enabled)
        t = (pin_text or "").strip()
        row.pin_text = t if t else None
        row.ttl_sec = int(ttl_sec)
        row.updated_at = datetime.utcnow()
        session.add(row)
        session.commit()
    except Exception:
        logger.exception("Не удалось сохранить настройки закрепа в БД")
        session.rollback()
    finally:
        session.close()


def _append_broadcast_pin_log(preview: str, ttl_sec: int, ok: int, fail: int) -> None:
    session = SessionLocal()
    try:
        pv = (preview or "").strip()[:600]
        session.add(
            BroadcastPinLog(
                pin_text_preview=pv or None,
                ttl_sec=int(ttl_sec),
                recipients_ok=int(ok),
                recipients_fail=int(fail),
            )
        )
        session.commit()
    except Exception:
        logger.exception("Не удалось записать журнал закрепа")
        session.rollback()
    finally:
        session.close()


def _load_broadcast_pin_log_recent(limit: int = 15) -> list:
    session = SessionLocal()
    try:
        return (
            session.query(BroadcastPinLog)
            .order_by(BroadcastPinLog.id.desc())
            .limit(limit)
            .all()
        )
    finally:
        session.close()


async def hydrate_broadcast_pin_from_db(state: FSMContext) -> None:
    """Подтянуть настройки закрепа из БД в FSM (переживают /start)."""
    row = _load_broadcast_pin_settings_row()
    if row is None:
        return
    await state.update_data(
        broadcast_pin_enabled=bool(row.enabled),
        broadcast_pin_custom_text=(row.pin_text or "").strip(),
        broadcast_pin_ttl_sec=int(row.ttl_sec or 0),
    )


def _broadcast_pin_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📌 Закрепить", callback_data="admin_broadcast_pin_setup"),
                InlineKeyboardButton(text="📍 Открепить", callback_data="admin_broadcast_pin_unpin"),
            ],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_broadcast")],
        ]
    )


def _broadcast_pin_duration_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="1 ч", callback_data="admin_broadcast_pin_dur_3600"),
                InlineKeyboardButton(text="6 ч", callback_data="admin_broadcast_pin_dur_21600"),
                InlineKeyboardButton(text="24 ч", callback_data="admin_broadcast_pin_dur_86400"),
            ],
            [InlineKeyboardButton(text="♾ Бессрочно", callback_data="admin_broadcast_pin_dur_0")],
            [InlineKeyboardButton(text="◀️ Отмена", callback_data="admin_broadcast_pin_setup_cancel")],
        ]
    )


async def _broadcast_pin_menu_html(state: FSMContext) -> str:
    db_row = _load_broadcast_pin_settings_row()
    enabled = bool(db_row.enabled) if db_row else False
    txt = (db_row.pin_text or "").strip() if db_row else ""
    ttl = int(db_row.ttl_sec or 0) if db_row else 0

    data = await state.get_data()
    if not txt:
        txt = (data.get("broadcast_pin_custom_text") or "").strip()
        if txt:
            enabled = bool(data.get("broadcast_pin_enabled"))
            ttl = int(data.get("broadcast_pin_ttl_sec") or ttl)

    parts: List[str] = ["<b>📌 Закрепление</b>", ""]
    if enabled and txt:
        preview = html.escape(txt[:200]) + ("…" if len(txt) > 200 else "")
        parts.append(f"✓ Вкл · {_broadcast_pin_ttl_ru(ttl)}\n<code>{preview}</code>")
    else:
        parts.append("<i>Активный текст в настройках не задан.</i>")

    logs = _load_broadcast_pin_log_recent(15)
    if logs:
        parts.append("")
        parts.append("<b>Отправки закрепа пользователям:</b>")
        for log in logs:
            dt = format_datetime_msk(log.created_at) if log.created_at else "—"
            pv_raw = (log.pin_text_preview or "").strip()
            pe = html.escape(pv_raw[:100]) + ("…" if len(pv_raw) > 100 else "")
            parts.append(
                f"• {html.escape(dt)} · {_broadcast_pin_ttl_ru(int(log.ttl_sec or 0))} · "
                f"✓{log.recipients_ok} · ✗{log.recipients_fail}\n  <code>{pe or '—'}</code>"
            )

    parts.append(
        "\n<i>После выбора срока текст рассылается всем пользователям бота (не заблокировавшим бота). "
        "Настройки и список отправок хранятся в базе и остаются после /start.</i>"
    )
    body = "\n".join(parts)
    if len(body) > 4000:
        body = body[:3980] + "\n\n<i>… обрезано (лимит Telegram).</i>"
    return body


async def _render_broadcast_pin_menu_msg(message: types.Message, state: FSMContext) -> None:
    await message.edit_text(
        await _broadcast_pin_menu_html(state),
        parse_mode="HTML",
        reply_markup=_broadcast_pin_menu_keyboard(),
    )


async def _render_broadcast_pin_menu_chat(chat_id: int, message_id: int, state: FSMContext) -> None:
    await bot.edit_message_text(
        chat_id=chat_id,
        message_id=message_id,
        text=await _broadcast_pin_menu_html(state),
        parse_mode="HTML",
        reply_markup=_broadcast_pin_menu_keyboard(),
    )


def _campaign_content_summary(msg: types.Message) -> str:
    """Краткое описание содержимого рассылки для журнала."""
    if msg.poll is not None:
        q = msg.poll.question.strip()
        return ("Опрос: " + q[:450] + "…") if len(q) > 450 else ("Опрос: " + q)
    if msg.text:
        t = msg.text.strip()
        return (t[:500] + "…") if len(t) > 500 else t
    if msg.caption:
        c = msg.caption.strip()
        line = f"Медиа: {c[:400]}"
        return line + "…" if len(c) > 400 else line
    labels = {
        ContentType.PHOTO: "Фото",
        ContentType.VIDEO: "Видео",
        ContentType.VIDEO_NOTE: "Видеосообщение",
        ContentType.DOCUMENT: "Документ",
        ContentType.AUDIO: "Аудио",
        ContentType.VOICE: "Голосовое",
        ContentType.ANIMATION: "GIF",
        ContentType.STICKER: "Стикер",
    }
    return labels.get(msg.content_type, f"Сообщение ({msg.content_type})")


# ==================== ГЛАВНОЕ МЕНЮ АДМИНА ====================

def get_admin_main_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats")],
        [
            InlineKeyboardButton(text="📈 Рассылки и опросы", callback_data="admin_broadcast_log_0"),
        ],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="admin_users")],
        [InlineKeyboardButton(text="💻 Системная информация", callback_data="admin_system")],
        [InlineKeyboardButton(text="📢 Рассылка", callback_data="admin_broadcast")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
    ])


def get_simple_users_keyboard(page: int = 0, total_pages: int = 1):
    """Простая клавиатура для списка пользователей (без блокировки)"""
    buttons = []
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="Пред.", callback_data=f"admin_users_page_{page-1}"))
    nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
    if page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton(text="След.", callback_data=f"admin_users_page_{page+1}"))
    if nav_buttons:
        buttons.append(nav_buttons)
    buttons.append(
        [InlineKeyboardButton(text="🔍 Найти по нику / ID", callback_data="admin_user_lookup_start")]
    )
    buttons.append(
        [
            InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu"),
            InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_admin_users_keyboard(users, page: int = 0, total_pages: int = 1):
    """Клавиатура со списком пользователей (одна кнопка на пользователя)"""
    buttons = []
    
    for user in users:
        display = f"@{user.username}" if user.username else f"ID:{user.telegram_id}"
        mark = "❌" if user.is_blocked else "🟢"
        buttons.append([InlineKeyboardButton(
            text=f"{mark} {display}",
            callback_data=f"user_actions_{user.telegram_id}"
        )])
    
    # Пагинация
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="Пред.", callback_data=f"admin_users_page_{page-1}"))
    nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
    if page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton(text="След.", callback_data=f"admin_users_page_{page+1}"))
    if nav_buttons:
        buttons.append(nav_buttons)

    buttons.append(
        [InlineKeyboardButton(text="🔍 Найти по нику / ID", callback_data="admin_user_lookup_start")]
    )
    buttons.append(
        [
            InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu"),
            InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
        ]
    )

    return InlineKeyboardMarkup(inline_keyboard=buttons)


# ==================== ОСНОВНЫЕ ОБРАБОТЧИКИ ====================

@router.message(Command("admin"))
async def admin_command(message: types.Message, state: FSMContext):
    """Команда /admin - вход в админ-панель"""
    if not is_admin(message.from_user.id):
        await message.answer("У вас нет доступа к админ-панели.")
        return

    st = await state.get_state()
    if st and "AdminUserLookupStates" in st:
        await state.clear()

    await message.answer(
        "👑 <b>Админ-панель</b>",
        parse_mode="HTML",
        reply_markup=get_admin_main_keyboard()
    )


@router.callback_query(lambda c: c.data == "admin_menu")
async def admin_menu(callback: types.CallbackQuery, state: FSMContext):
    """Возврат в главное меню админа"""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return

    st = await state.get_state()
    if st and "AdminUserLookupStates" in st:
        await state.clear()

    clear_main_menu_message_id(callback.from_user.id)
    await callback.message.edit_text(
        "👑 <b>Админ-панель</b>",
        parse_mode="HTML",
        reply_markup=get_admin_main_keyboard()
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin_users")
async def admin_users(callback: types.CallbackQuery, state: FSMContext):
    """Список пользователей"""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return

    st = await state.get_state()
    if st and "AdminUserLookupStates" in st:
        await state.clear()

    await show_users_page(callback.message, 0)


async def show_users_page(message: types.Message, page: int):
    """Показать страницу со списком пользователей"""
    session = SessionLocal()
    per_page = 10
    users = session.query(User).offset(page * per_page).limit(per_page).all()
    total_users = session.query(User).count()
    total_pages = (total_users + per_page - 1) // per_page if total_users > 0 else 1
    
    if not users:
        await message.edit_text("Пользователи не найдены", reply_markup=get_simple_users_keyboard(page, total_pages))
        session.close()
        return
    
    text = "👥 Список пользователей\n\n"
    for i, user in enumerate(users, start=page * per_page + 1):
        mark = "❌" if user.is_blocked else "🟢"
        uname = f"@{user.username}" if user.username else f"ID:{user.telegram_id}"
        tasks_count = session.query(Task).filter_by(user_id=user.id).count()
        text += f"{i}. {mark}{uname} | работ: {tasks_count}\n"
    
    session.close()
    await message.edit_text(text, reply_markup=get_admin_users_keyboard(users, page, total_pages))


@router.callback_query(lambda c: c.data.startswith("admin_users_page_"))
async def admin_users_page(callback: types.CallbackQuery):
    """Пагинация списка пользователей"""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    page = int(callback.data.split("_")[3])
    await show_users_page(callback.message, page)
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin_user_lookup_start")
async def admin_user_lookup_start(callback: types.CallbackQuery, state: FSMContext):
    """Запрос username / Telegram ID для проверки наличия в базе."""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return

    await state.set_state(AdminUserLookupStates.waiting_for_username)
    await callback.message.edit_text(
        "🔍 <b>Поиск пользователя</b>\n\n"
        "Отправьте <b>username</b> (с @ или без) или числовой <b>Telegram ID</b>.\n\n"
        "Если пользователь есть в боте — пришлю ссылку на профиль и краткую статистику.",
        parse_mode="HTML",
        reply_markup=get_admin_user_lookup_prompt_keyboard(),
    )
    await callback.answer()


@router.message(
    StateFilter(AdminUserLookupStates.waiting_for_username),
    F.text,
    ~F.text.startswith("/"),
)
async def admin_user_lookup_receive(message: types.Message, state: FSMContext):
    """Обработка введённого ника или ID."""
    if not is_admin(message.from_user.id):
        await state.clear()
        return

    raw = _normalize_user_lookup_query(message.text or "")
    if not raw:
        await message.answer("Пустой запрос. Введите username или ID.")
        return

    session = SessionLocal()
    try:
        user = None
        if raw.isdigit() and int(raw) > 0:
            user = session.query(User).filter_by(telegram_id=int(raw)).first()
        if user is None:
            user = (
                session.query(User)
                .filter(User.username.isnot(None))
                .filter(func.lower(User.username) == raw.lower())
                .first()
            )
        card = _format_admin_user_found_card(session, user) if user else None
    finally:
        session.close()

    if user:
        await message.answer(
            card,
            parse_mode="HTML",
            reply_markup=get_admin_user_lookup_result_keyboard(),
        )
        await state.clear()
    else:
        await message.answer(
            "❌ <b>Пользователь не найден</b>\n\n"
            "Такого username или ID нет в базе бота. "
            "Проверьте написание и попробуйте снова.",
            parse_mode="HTML",
            reply_markup=get_admin_user_lookup_prompt_keyboard(),
        )


@router.message(StateFilter(AdminUserLookupStates.waiting_for_username), ~F.text)
async def admin_user_lookup_need_text(message: types.Message):
    """В состоянии поиска ожидаем текст; команды (/cancel и т.д.) уходят другим обработчикам."""
    if not is_admin(message.from_user.id):
        return
    await message.answer("Отправьте username или числовой ID текстовым сообщением.")


@router.callback_query(lambda c: c.data.startswith("user_actions_"))
async def user_actions_menu(callback: types.CallbackQuery):
    """Показать меню действий с пользователем (блокировка/разблокировка)"""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    user_id = int(callback.data.split("_")[2])
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    
    if not user:
        await callback.answer("Пользователь не найден", show_alert=True)
        session.close()
        return
    
    username = f"@{user.username}" if user.username else f"ID: {user.telegram_id}"
    status_text = "🔴 не активен (заблокирован)" if user.is_blocked else "🟢 активен"
    
    # Кнопка действия
    if user.is_blocked:
        action_button = InlineKeyboardButton(text="🟢 Разблокировать", callback_data=f"unblock_user_{user_id}")
    else:
        action_button = InlineKeyboardButton(text="🔴 Заблокировать", callback_data=f"block_user_{user_id}")
    
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [action_button],
            [
                InlineKeyboardButton(text="◀️ Назад к списку", callback_data="admin_users"),
                InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
            ],
        ]
    )
    
    await callback.message.edit_text(
        f"👤 Пользователь: {username}\n\n"
        f"Статус: {status_text}\n"
        f"ID: {user.telegram_id}\n"
        f"Работ: {len(user.tasks)}\n"
        f"Бригад: {len(user.teams)}\n\n"
        "Действие:",
        reply_markup=keyboard
    )
    await callback.answer()
    session.close()


@router.callback_query(lambda c: c.data.startswith("block_user_"))
async def block_user(callback: types.CallbackQuery):
    """Заблокировать пользователя"""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    user_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    
    if user:
        user.is_blocked = True
        session.commit()
        await callback.answer(f"Пользователь {user_id} заблокирован", show_alert=True)
        
        try:
            await bot.send_message(user_id, "Ваш аккаунт заблокирован администратором.")
        except Exception:
            pass
    session.close()
    
    # Возвращаемся к списку пользователей
    await show_users_page(callback.message, 0)


@router.callback_query(lambda c: c.data.startswith("unblock_user_"))
async def unblock_user(callback: types.CallbackQuery):
    """Разблокировать пользователя"""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    user_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    
    if user:
        user.is_blocked = False
        session.commit()
        await callback.answer(f"Пользователь {user_id} разблокирован", show_alert=True)
        
        try:
            await bot.send_message(user_id, "Ваш аккаунт разблокирован.")
        except Exception:
            pass
    session.close()
    
    # Возвращаемся к списку пользователей
    await show_users_page(callback.message, 0)


# ==================== ОСТАЛЬНЫЕ ФУНКЦИИ АДМИНКИ ====================

@router.callback_query(lambda c: c.data == "admin_stats")
async def admin_stats(callback: types.CallbackQuery):
    """Статистика бота"""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    session = SessionLocal()
    total_users = session.query(User).count()
    blocked_users = session.query(User).filter_by(is_blocked=True).count()
    total_subjects = session.query(Subject).count()
    total_tasks = session.query(Task).count()
    total_team_tasks = session.query(TeamTask).count()
    total_teams = session.query(Team).count()
    total_files = session.query(File).count()
    total_broadcasts = session.query(BroadcastCampaign).count()
    poll_campaigns = session.query(BroadcastCampaign).filter_by(kind="poll").count()
    total_poll_votes = session.query(PollVote).count()
    session.close()
    
    text = "📊 <b>Статистика бота</b>\n\n"
    text += "👥 <b>Пользователи</b>\n"
    text += f"Всего: {total_users}\n"
    text += f"🟢 активных: {total_users - blocked_users}\n"
    text += f"🔴 заблокировано: {blocked_users}\n\n"
    text += "📚 <b>Учёба</b>\n"
    text += f"Предметов: {total_subjects}\n"
    text += f"Индивидуальных работ: {total_tasks}\n"
    text += f"Командных работ: {total_team_tasks}\n"
    text += f"Бригад: {total_teams}\n"
    text += f"Загружено файлов: {total_files}\n\n"
    text += "📣 <b>Рассылки и голоса</b>\n"
    text += f"Рассылок всего: {total_broadcasts} (опросов: {poll_campaigns})\n"
    text += f"Учтённых голосов в опросах: {total_poll_votes}\n"
    text += "\n<i>Журнал и детали — «📈 Рассылки и опросы» в админ-меню.</i>"
    text += "\n<i>Активность в Telegram-боте, веб-приложение и остальной срез — «📑 Расширенная статистика» ниже.</i>"
    
    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="📈 Журнал рассылок", callback_data="admin_broadcast_log_0"),
            ],
            [
                InlineKeyboardButton(text="📑 Расширенная статистика", callback_data="admin_stats_extended"),
            ],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
        ])
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin_stats_extended")
async def admin_stats_extended(callback: types.CallbackQuery):
    """Расширенная статистика по БД и логам."""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return

    session = SessionLocal()
    try:
        full = _build_extended_stats_html(session)
    finally:
        session.close()

    chunks = _split_long_stats_message(full)
    await callback.message.edit_text(
        chunks[0],
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="📊 Краткая статистика", callback_data="admin_stats")],
                [InlineKeyboardButton(text="◀️ Админ-меню", callback_data="admin_menu")],
            ]
        ),
    )
    for extra in chunks[1:]:
        await callback.message.answer(extra, parse_mode="HTML")
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin_system")
async def admin_system(callback: types.CallbackQuery):
    """Системная информация"""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    uptime_seconds = int(time.time() - start_time)
    uptime_days = uptime_seconds // 86400
    uptime_hours = (uptime_seconds % 86400) // 3600
    uptime_minutes = (uptime_seconds % 3600) // 60

    db_size = os.path.getsize(DATABASE_PATH) if os.path.exists(DATABASE_PATH) else 0
    db_size_mb = db_size / (1024 * 1024)

    session = SessionLocal()
    try:
        perf_block, db_probe = _sqlite_speed_probe_html(session)
        pg_block = _postgres_migration_readiness_html(session, db_probe)
    finally:
        session.close()

    text = "💻 <b>Системная информация</b>\n"
    head_raw = "\n".join(
        [
            f"{'uptime':<12} {uptime_days}д {uptime_hours}ч {uptime_minutes}м",
            f"{'sqlite, mb':<12} {db_size_mb:.2f}",
            f"{'админов':<12} {len(ADMIN_IDS)}",
            f"{'режим':<12} рабочий",
        ]
    )
    text += f"<pre>{html.escape(head_raw)}</pre>\n\n"
    text += perf_block + "\n\n" + pg_block

    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
        ])
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin_broadcast")
async def admin_broadcast(callback: types.CallbackQuery, state: FSMContext):
    """Меню рассылки — сначала тип (обычная / опрос), затем получатели."""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return

    await state.update_data(broadcast_kind=None, target_user_id=None)

    await callback.message.edit_text(
        "📢 <b>Рассылка</b>\n\n"
        "Выберите тип:\n"
        "• <b>Обычная</b> — текст, медиа, пересылка и т.д.\n"
        "• <b>Опрос</b> — только опрос (Poll).\n\n"
        "<i>Закрепление: «📌 Закрепление» → текст → срок; сразу у всех пользователей.</i>\n\n",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📨 Обычная рассылка", callback_data="admin_broadcast_kind_regular")],
            [InlineKeyboardButton(text="📊 Рассылка опроса", callback_data="admin_broadcast_kind_poll")],
            [InlineKeyboardButton(text="📌 Закрепление", callback_data="admin_broadcast_pin_block")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")],
        ]),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin_broadcast_pin_block")
async def admin_broadcast_pin_block(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    cur = await state.get_state()
    if cur in (
        BroadcastStates.waiting_for_pin_text.state,
        BroadcastStates.waiting_for_pin_duration.state,
    ):
        data = await state.get_data()
        prev = data.get("_pin_setup_prev_state")
        await state.update_data(
            _pin_draft_text=None,
            _pin_ui_chat_id=None,
            _pin_ui_message_id=None,
            _pin_setup_prev_state=None,
        )
        await state.set_state(prev if prev else None)
    await hydrate_broadcast_pin_from_db(state)
    await _render_broadcast_pin_menu_msg(callback.message, state)
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin_broadcast_pin_setup")
async def admin_broadcast_pin_setup(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    await state.update_data(
        _pin_ui_chat_id=callback.message.chat.id,
        _pin_ui_message_id=callback.message.message_id,
        _pin_setup_prev_state=await state.get_state(),
        _pin_draft_text=None,
    )
    await state.set_state(BroadcastStates.waiting_for_pin_text)
    await callback.message.edit_text(
        "<b>Текст для закрепа</b>\nОдним сообщением в чат.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Отмена", callback_data="admin_broadcast_pin_setup_cancel")],
            ]
        ),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin_broadcast_pin_setup_cancel")
async def admin_broadcast_pin_setup_cancel(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    data = await state.get_data()
    prev = data.get("_pin_setup_prev_state")
    await state.update_data(
        _pin_draft_text=None,
        _pin_ui_chat_id=None,
        _pin_ui_message_id=None,
        _pin_setup_prev_state=None,
    )
    await state.set_state(prev if prev else None)
    await hydrate_broadcast_pin_from_db(state)
    try:
        await _render_broadcast_pin_menu_msg(callback.message, state)
    except TelegramBadRequest:
        pass
    await callback.answer()


@router.callback_query(
    StateFilter(BroadcastStates.waiting_for_pin_duration),
    F.data.startswith("admin_broadcast_pin_dur_"),
)
async def admin_broadcast_pin_dur(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    try:
        sec = int(callback.data.rsplit("_", 1)[-1])
    except ValueError:
        await callback.answer("Ошибка", show_alert=True)
        return
    if sec not in (0, 3600, 21600, 86400):
        await callback.answer("Ошибка", show_alert=True)
        return
    data = await state.get_data()
    draft = (data.get("_pin_draft_text") or "").strip()
    if not draft:
        await callback.answer("Нет текста", show_alert=True)
        return
    prev = data.get("_pin_setup_prev_state")
    await state.update_data(
        broadcast_pin_custom_text=draft[:4096],
        broadcast_pin_ttl_sec=sec,
        broadcast_pin_enabled=True,
        _pin_draft_text=None,
        _pin_ui_chat_id=None,
        _pin_ui_message_id=None,
        _pin_setup_prev_state=None,
    )
    _persist_broadcast_pin_settings_to_db(True, draft[:4096], sec)
    await state.set_state(prev if prev else None)
    try:
        await _render_broadcast_pin_menu_msg(callback.message, state)
    except TelegramBadRequest:
        pass

    adm_chat = callback.message.chat.id
    adm_thread = getattr(callback.message, "message_thread_id", None)
    preview_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")],
        ]
    )

    await callback.answer("Готово")
    asyncio.create_task(
        _mass_pin_push_to_users_background(
            draft[:4096],
            sec,
            preview_kb,
            adm_chat,
            adm_thread,
        )
    )


@router.callback_query(lambda c: c.data == "admin_broadcast_pin_unpin")
async def admin_broadcast_pin_unpin(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    chat_id = callback.message.chat.id
    try:
        chat = await bot.get_chat(chat_id)
    except TelegramBadRequest:
        await callback.answer("Не вышло", show_alert=True)
        return
    if getattr(chat, "pinned_message", None) is None:
        await callback.answer("Закреплённых сообщений нет", show_alert=True)
        return
    try:
        await bot.unpin_chat_message(chat_id=chat_id)
        await callback.answer("Готово")
    except TelegramBadRequest:
        await callback.answer("Не вышло", show_alert=True)


# ==================== РАССЫЛКА (продолжение) ====================

def get_select_user_keyboard(page: int = 0, total_pages: int = 1):
    """Клавиатура выбора пользователя для рассылки с пагинацией"""
    from models import SessionLocal, User
    buttons = []
    session = SessionLocal()
    per_page = 5
    users = session.query(User).offset(page * per_page).limit(per_page).all()
    
    for user in users:
        username = f"@{user.username}" if user.username else f"ID:{user.telegram_id}"
        mark = "🔴" if user.is_blocked else "🟢"
        buttons.append([InlineKeyboardButton(text=f"{mark} {username}", callback_data=f"admin_broadcast_select_user_{user.telegram_id}")])
    
    session.close()
    
    # Пагинация
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="Пред.", callback_data=f"admin_select_user_page_{page-1}"))
    nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
    if page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton(text="След.", callback_data=f"admin_select_user_page_{page+1}"))
    
    if nav_buttons:
        buttons.append(nav_buttons)
    
    buttons.append([InlineKeyboardButton(text="✏️ Ввести ID вручную", callback_data="admin_broadcast_manual_id")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_broadcast")])
    buttons.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_cancel_keyboard():
    """Отмена рассылки на шаге контента или ввода ID."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отменить рассылку", callback_data="admin_broadcast_cancel")]
    ])


def _broadcast_recipients_keyboard() -> InlineKeyboardMarkup:
    """Кому слать после выбора типа рассылки."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📨 Всем пользователям", callback_data="admin_broadcast_all")],
        [InlineKeyboardButton(text="👤 Конкретному пользователю", callback_data="admin_broadcast_select_user")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_broadcast")],
    ])


def _broadcast_send_prompt_html(broadcast_kind: Optional[str]) -> str:
    """Текст шага «отправьте контент» в зависимости от типа рассылки."""
    pin_ref = (
        "<i>Закреп настраивается в «📌 Закрепление» и сразу рассылается пользователям бота.</i>\n\n"
    )
    if broadcast_kind == "poll":
        return (
            "📊 Отправьте <b>опрос</b> (Poll): в поле ввода Telegram нажмите «Опрос» / Poll.\n\n"
            "<i>У каждого получателя будет свой экземпляр опроса.</i>\n\n"
            f"{pin_ref}"
            "<i>Отмена — «❌ Отменить рассылку».</i>"
        )
    return (
        "📝 Отправьте контент рассылки:\n"
        "• текст;\n"
        "• фото или видео с подписью;\n"
        "• голосовое сообщение, видеокружок, файл, стикер;\n"
        "• пересланное сообщение.\n\n"
        "<i>Альбом из нескольких медиа здесь не поддерживается — отправляйте по одному сообщению.</i>\n\n"
        f"{pin_ref}"
        "<i>Отмена — «❌ Отменить рассылку».</i>\n\n"
        "<i>Опрос сюда не отправляйте — для этого есть «Рассылка опроса».</i>"
    )


@router.callback_query(lambda c: c.data == "admin_broadcast_kind_regular")
async def broadcast_kind_regular(callback: types.CallbackQuery, state: FSMContext):
    """Обычная рассылка — дальше выбор получателей."""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    await state.update_data(broadcast_kind="regular")
    await callback.message.edit_text(
        "📨 <b>Обычная рассылка</b>\n\nКому отправить?",
        parse_mode="HTML",
        reply_markup=_broadcast_recipients_keyboard(),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin_broadcast_kind_poll")
async def broadcast_kind_poll(callback: types.CallbackQuery, state: FSMContext):
    """Рассылка опроса — дальше выбор получателей."""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    await state.update_data(broadcast_kind="poll")
    await callback.message.edit_text(
        "📊 <b>Рассылка опроса</b>\n\nКому отправить?\n\n"
        "<i>У каждого пользователя будет свой опрос; итоги в одном месте не суммируются.</i>",
        parse_mode="HTML",
        reply_markup=_broadcast_recipients_keyboard(),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin_broadcast_select_user")
async def broadcast_select_user_start(callback: types.CallbackQuery):
    """Начало выбора пользователя для рассылки"""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    session = SessionLocal()
    total_users = session.query(User).count()
    per_page = 5
    total_pages = (total_users + per_page - 1) // per_page if total_users > 0 else 1
    session.close()
    
    if total_users == 0:
        await callback.message.edit_text(
            "👥 Нет зарегистрированных пользователей.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_broadcast")]
            ])
        )
        await callback.answer()
        return
    
    await callback.message.edit_text(
        "👥 Выберите пользователя для рассылки:",
        reply_markup=get_select_user_keyboard(0, total_pages)
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("admin_select_user_page_"))
async def broadcast_users_page(callback: types.CallbackQuery):
    """Пагинация списка пользователей для выбора"""
    print(f"DEBUG: callback.data = '{callback.data}'")
    print(f"DEBUG: split result = {callback.data.split('_')}")
    
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    parts = callback.data.split("_")
    print(f"DEBUG: parts = {parts}")
    print(f"DEBUG: last part = '{parts[-1]}'")
    
    try:
        page = int(parts[-1])
        print(f"DEBUG: page = {page}")
    except (IndexError, ValueError) as e:
        print(f"DEBUG: Ошибка - {e}")
        await callback.answer("Ошибка: неверный формат страницы", show_alert=True)
        return
    
    session = SessionLocal()
    total_users = session.query(User).count()
    per_page = 5
    total_pages = (total_users + per_page - 1) // per_page if total_users > 0 else 1
    session.close()
    
    await callback.message.edit_text(
        "👥 Выберите пользователя для рассылки:",
        reply_markup=get_select_user_keyboard(page, total_pages)
    )
    await callback.answer()
@router.callback_query(lambda c: c.data.startswith("admin_broadcast_select_user_"))
async def broadcast_user_selected(callback: types.CallbackQuery, state: FSMContext):
    """Пользователь выбран из списка"""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    user_id = int(callback.data.split("_")[4])
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    username = f"@{user.username}" if user and user.username else f"ID: {user_id}"
    session.close()
    
    await state.update_data(target_user_id=user_id)
    await state.set_state(BroadcastStates.waiting_for_message)

    data = await state.get_data()
    prompt = _broadcast_send_prompt_html(data.get("broadcast_kind"))

    await callback.message.edit_text(
        f"✅ Выбран пользователь: {username}\n\n" + prompt,
        parse_mode="HTML",
        reply_markup=get_cancel_keyboard(),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin_broadcast_manual_id")
async def broadcast_manual_id(callback: types.CallbackQuery, state: FSMContext):
    """Ручной ввод ID пользователя"""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    await callback.message.edit_text(
        "✏️ Введите Telegram ID пользователя:\n\n"
        "Например: 123456789\n\n"
        "<i>Отмена — кнопка ниже.</i>",
        parse_mode="HTML",
        reply_markup=get_cancel_keyboard()
    )
    await state.set_state(BroadcastStates.waiting_for_user_id)
    await callback.answer()


@router.message(BroadcastStates.waiting_for_user_id)
async def broadcast_user_get_id(message: types.Message, state: FSMContext):
    """Получение ID пользователя (ручной ввод)"""
    if not is_admin(message.from_user.id):
        await message.answer("Нет доступа.")
        return

    try:
        user_id = int(message.text.strip())
        
        session = SessionLocal()
        user = session.query(User).filter_by(telegram_id=user_id).first()
        session.close()
        
        if not user:
            await message.answer(
                f"Пользователь с ID {user_id} не найден.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ К выбору пользователя", callback_data="admin_broadcast_select_user")]
                ])
            )
            return
        
        await state.update_data(target_user_id=user_id)
        await state.set_state(BroadcastStates.waiting_for_message)

        username = f"@{user.username}" if user.username else f"ID: {user_id}"
        data = await state.get_data()
        prompt = _broadcast_send_prompt_html(data.get("broadcast_kind"))
        await message.answer(
            f"✅ Выбран пользователь: {username}\n\n" + prompt,
            parse_mode="HTML",
            reply_markup=get_cancel_keyboard(),
        )
    except ValueError:
        await message.answer(
            "Неверный ID. Введите число.",
            reply_markup=get_cancel_keyboard()
        )


@router.callback_query(lambda c: c.data == "admin_broadcast_all")
async def broadcast_all_start(callback: types.CallbackQuery, state: FSMContext):
    """Начало рассылки всем пользователям"""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return

    await state.set_state(BroadcastStates.waiting_for_message)

    data = await state.get_data()
    kind = data.get("broadcast_kind")
    if kind == "poll":
        title = "📊 <b>Рассылка опроса — всем</b>\n\n"
    elif kind == "regular":
        title = "📨 <b>Обычная рассылка — всем</b>\n\n"
    else:
        title = "📢 <b>Рассылка всем</b>\n\n"

    await callback.message.edit_text(
        title + _broadcast_send_prompt_html(kind),
        parse_mode="HTML",
        reply_markup=get_cancel_keyboard(),
    )
    await callback.answer()


@router.message(BroadcastStates.waiting_for_pin_text)
async def broadcast_pin_text_receive(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("Нет доступа.")
        return
    if not message.text or not str(message.text).strip():
        await message.answer("Нужен текст одним сообщением.")
        return
    if message.text.startswith("/"):
        return
    text_in = str(message.text).strip()[:4096]
    await state.update_data(_pin_draft_text=text_in)
    await state.set_state(BroadcastStates.waiting_for_pin_duration)
    data = await state.get_data()
    chat_id = data.get("_pin_ui_chat_id")
    mid = data.get("_pin_ui_message_id")
    if chat_id is not None and mid is not None:
        try:
            await bot.edit_message_text(
                chat_id=int(chat_id),
                message_id=int(mid),
                text="<b>Срок закрепа у получателей</b>",
                parse_mode="HTML",
                reply_markup=_broadcast_pin_duration_keyboard(),
            )
        except TelegramBadRequest:
            await message.answer(
                "Срок — кнопками:",
                reply_markup=_broadcast_pin_duration_keyboard(),
            )
    try:
        await message.delete()
    except Exception:
        pass


@router.message(BroadcastStates.waiting_for_pin_duration)
async def broadcast_pin_duration_stray(message: types.Message):
    if is_admin(message.from_user.id):
        await message.answer("Срок — кнопками выше.")


@router.message(BroadcastStates.waiting_for_message)
async def broadcast_send(message: types.Message, state: FSMContext):
    """Отправка сообщения (всем или конкретному пользователю)"""
    if not is_admin(message.from_user.id):
        await message.answer("Нет доступа.")
        return

    data = await state.get_data()
    compose_kb = get_cancel_keyboard()

    if message.media_group_id is not None:
        await message.answer(
            "⚠️ Альбом из нескольких фото/видео приходит несколькими сообщениями, "
            "и рассылка повторилась бы несколько раз. Отправьте одно медиа или одно сообщение.",
            reply_markup=compose_kb,
        )
        return

    target_user_id = data.get("target_user_id")
    broadcast_kind = data.get("broadcast_kind")

    if broadcast_kind == "poll" and message.poll is None:
        await message.answer(
            "Вы выбрали рассылку <b>опроса</b>. Отправьте сообщение с опросом "
            "(кнопка «Опрос» / Poll у поля ввода).",
            parse_mode="HTML",
            reply_markup=compose_kb,
        )
        return

    if broadcast_kind == "regular" and message.poll is not None:
        await message.answer(
            "Вы выбрали <b>обычную</b> рассылку — без опроса. "
            "Отмените и выберите «Рассылка опроса», если нужен опрос.",
            parse_mode="HTML",
            reply_markup=compose_kb,
        )
        return

    # Клавиатура с главным меню для всех получателей
    user_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
    ])

    if target_user_id:
        try:
            sent_msg = await _broadcast_deliver_to_chat(target_user_id, message, user_keyboard)
        except Exception as e:
            try:
                _persist_broadcast_campaign(message, target_user_id, True, None, 0, 1)
            except Exception:
                logger.exception("Не удалось записать кампанию после ошибки Telegram")
            await message.answer(
                f"⚠️ Ошибка при отправке: {e}",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
                ]),
            )
            await _clear_broadcast_fsm_keep_pin(state)
            return

        campaign_id: Optional[int] = None
        try:
            campaign_id = _persist_broadcast_campaign(message, target_user_id, True, sent_msg, 1, 0)
        except Exception as persist_e:
            logger.warning("Доставка в Telegram прошла, журнал кампании не записан: %s", persist_e)

        session = SessionLocal()
        user = session.query(User).filter_by(telegram_id=target_user_id).first()
        username = f"@{user.username}" if user and user.username else f"ID: {target_user_id}"
        session.close()

        row1 = [
            InlineKeyboardButton(text="📈 Журнал рассылок", callback_data="admin_broadcast_log_0"),
        ]
        if campaign_id:
            row1.insert(
                0,
                InlineKeyboardButton(
                    text=f"📋 Кампания #{campaign_id}",
                    callback_data=f"admin_broadcast_detail_{campaign_id}",
                ),
            )
        detail_btn = InlineKeyboardMarkup(
            inline_keyboard=[
                row1,
                [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")],
            ]
        )
        if campaign_id:
            extra_c = f"\n\n📋 Кампания записана (#{campaign_id})."
        else:
            extra_c = "\n\n<i>Журнал не сохранился — доставка пользователю выполнена.</i>"
        await message.answer(
            f"✅ Рассылка доставлена пользователю {username}.{extra_c}",
            parse_mode="HTML",
            reply_markup=detail_btn,
        )
    else:
        status_msg = await message.answer("⏳ Начинаю рассылку…")

        session = SessionLocal()
        users = session.query(User).filter_by(is_blocked=False).all()
        total = len(users)
        session.close()

        success = 0
        failed = 0
        instances: list[tuple[int, types.Message]] = []

        for u in users:
            try:
                sm = await _broadcast_deliver_to_chat(u.telegram_id, message, user_keyboard)
            except Exception as ex:
                failed += 1
                logger.warning(
                    "Рассылка: ошибка доставки user_id=%s: %s",
                    u.telegram_id,
                    ex,
                )
                await asyncio.sleep(0.05)
                continue
            success += 1
            poll = getattr(sm, "poll", None)
            if poll is not None:
                instances.append((u.telegram_id, sm))
            await asyncio.sleep(0.05)

        try:
            campaign_id = _persist_broadcast_campaign(
                message, None, False, None, success, failed, poll_pairs=instances
            )
        except Exception as persist_e:
            logger.warning("Массовая рассылка доставлена, журнал кампании не записан: %s", persist_e)
            campaign_id = None

        extra = ""
        if campaign_id and message.poll:
            extra = f"\n\n📋 Кампания #{campaign_id} — см. «📈 Рассылки и опросы»."

        await status_msg.edit_text(
            "✅ Рассылка завершена\n\n"
            f"📨 Отправлено: {success}\n"
            f"⚠️ Ошибок: {failed}\n"
            f"👥 Всего пользователей: {total}"
            f"{extra}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="📈 Аналитика", callback_data="admin_broadcast_log_0"),
                    InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu"),
                ]
            ]),
        )

    await _clear_broadcast_fsm_keep_pin(state)


def _persist_broadcast_campaign(
    message: types.Message,
    target_user_id: Optional[int],
    single: bool,
    sent_msg: Optional[types.Message],
    ok: int,
    fail: int,
    poll_pairs: Optional[list[tuple[int, types.Message]]] = None,
) -> Optional[int]:
    """Сохранить запись о рассылке; для опросов — экземпляры poll_id. Возвращает id кампании."""
    session = SessionLocal()
    try:
        p = message.poll
        summary = _clamp_db_text(_campaign_content_summary(message), 1000)
        campaign = BroadcastCampaign(
            admin_telegram_id=message.from_user.id,
            kind="poll" if p else "regular",
            target="single" if single else "all",
            target_user_telegram_id=target_user_id if single else None,
            content_summary=summary,
            poll_question=_clamp_db_text(p.question, 512) if p else None,
            poll_options_json=json.dumps([o.text for o in p.options], ensure_ascii=False) if p else None,
            poll_type=p.type if p else None,
            sent_ok=ok,
            sent_fail=fail,
        )
        session.add(campaign)
        session.flush()
        cid = campaign.id

        if poll_pairs:
            for uid, sm in poll_pairs:
                pl = getattr(sm, "poll", None)
                if pl is None:
                    continue
                session.add(
                    BroadcastPollInstance(
                        campaign_id=cid,
                        poll_id=pl.id,
                        user_telegram_id=uid,
                        message_id=sm.message_id,
                    )
                )
        elif sent_msg is not None:
            pl = getattr(sent_msg, "poll", None)
            if pl is not None:
                session.add(
                    BroadcastPollInstance(
                        campaign_id=cid,
                        poll_id=pl.id,
                        user_telegram_id=target_user_id,
                        message_id=sent_msg.message_id,
                    )
                )

        session.commit()
        return cid
    except Exception:
        session.rollback()
        return None
    finally:
        session.close()


@router.callback_query(lambda c: c.data == "admin_broadcast_cancel")
async def cancel_broadcast_callback(callback: types.CallbackQuery, state: FSMContext):
    """Отмена рассылки по кнопке"""
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    await _clear_broadcast_fsm_keep_pin(state)
    await callback.message.edit_text(
        "⏹ Рассылка отменена.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
        ])
    )
    await callback.answer()


@router.message(Command("cancel"))
async def cancel_command(message: types.Message, state: FSMContext):
    """Отмена любой операции"""
    current_state = await state.get_state()
    if current_state:
        await state.clear()
        await message.answer(
            "⏹ Операция отменена.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
            ])
        )
    else:
        await message.answer("Нет активной операции для отмены.")
