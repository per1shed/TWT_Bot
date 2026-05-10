import html
import time
import asyncio
import os
import json
import subprocess
from typing import List, Optional
from collections import Counter
from datetime import datetime, timedelta
from aiogram import F, Router, types
from aiogram.enums import ContentType
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy import func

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
    user_team_association,
)
from config import ADMIN_IDS, DATABASE_PATH
import logging
from bot import bot
from main_menu_tracking import clear_main_menu_message_id
from msk_time import format_datetime_msk, poll_question_with_msk_note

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

    bytes_sum = session.query(func.coalesce(func.sum(File.file_size), 0)).scalar() or 0
    subj_rows = (
        session.query(Subject.name, func.count(File.id))
        .join(File, File.subject_id == Subject.id)
        .group_by(Subject.id)
        .order_by(func.count(File.id).desc())
        .limit(3)
        .all()
    )
    team_rows = (
        session.query(Team.name, func.count(File.id))
        .join(File, File.team_id == Team.id)
        .group_by(Team.id)
        .order_by(func.count(File.id).desc())
        .limit(3)
        .all()
    )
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

    poll_camps = (
        session.query(BroadcastCampaign)
        .filter_by(kind="poll")
        .order_by(BroadcastCampaign.created_at.desc())
        .limit(5)
        .all()
    )

    deltas: list[float] = []
    for cid, fv in (
        session.query(PollVote.campaign_id, func.min(PollVote.updated_at)).group_by(PollVote.campaign_id).all()
    ):
        camp = session.query(BroadcastCampaign).filter_by(id=cid).first()
        if camp and camp.created_at and fv:
            deltas.append((fv - camp.created_at).total_seconds())

    rev = _git_revision_short()

    # ----- A: продукт и срез -----
    lines.append("📑 <b>Расширенная статистика</b>")
    lines.append(
        "<i>Бот учёта работ, файлов, бригад и рассылок. Цифры — из нашей БД, не из Telegram Analytics.</i>\n"
    )
    lines.append("🏷️ <b>Продукт и срез</b>")
    lines.append("· Назначение: учёт заданий, материалов, командных работ и опросов для аудитории.")
    lines.append(f'· Версия развёртывания: <code>{html.escape(rev)}</code> <i>(метка сборки; не «релиз» в магазине)</i>')
    lines.append(f"· Дата среза данных: <b>{html.escape(format_datetime_msk(now))}</b>\n")

    # ----- B: масштаб -----
    lines.append("📈 <b>Масштаб аудитории</b>")
    lines.append(f"· Пользователей в базе: <b>{total_users}</b> (🟢 не заблокировали бота: {unblocked} · 🔴 заблокировали: {blocked})")
    lines.append(f"· Новые регистрации: за 7 дней — {nu7}, за 30 дней — {nu30}")
    lines.append("")
    lines.append("🔔 <b>Активность (прокси-метрика)</b>")
    lines.append(
        "<i>Уникальные пользователи с действием в боте за период: файлы, работы, голоса в опросах. "
        "Это не DAU/WAU/MAU из Telegram.</i>"
    )
    lines.append(f"· За 24 часа: <b>{dau}</b>")
    lines.append(f"· За 7 дней: <b>{wau}</b>")
    lines.append(f"· За 30 дней: <b>{mau}</b>")
    lines.append(f"· Без действий 30+ дней (среди не заблокированных): <b>{inactive}</b>\n")

    lines.append("📚 <b>Контент и объём данных</b>")
    lines.append(
        f"· Предметов: {session.query(Subject).count()} · индивидуальных работ: {session.query(Task).count()} · "
        f"командных работ: {session.query(TeamTask).count()}"
    )
    lines.append(f"· Файлов загружено: {session.query(File).count()} · бригад: {session.query(Team).count()}")
    lines.append(f"· Рассылок всего: {session.query(BroadcastCampaign).count()}\n")

    # ----- C: надёжность коммуникаций -----
    lines.append("✅ <b>Рассылки и доставка</b>")
    camps = session.query(BroadcastCampaign).order_by(BroadcastCampaign.created_at.desc()).limit(8).all()
    if camps:
        for c in camps:
            tot = c.sent_ok + c.sent_fail
            pct = int(100 * c.sent_ok / tot) if tot else 0
            kind_emoji = "📊 " if c.kind == "poll" else "✉️ "
            lines.append(f"· {kind_emoji}Кампания #{c.id}: успешно {c.sent_ok}/{tot} ({pct}%)")
    else:
        lines.append("· Кампаний пока нет")

    if poll_camps:
        lines.append("")
        lines.append("🗳️ <b>Опросы (детализация)</b>")
        lines.append("<i>Доставлено — число экземпляров в чатах; проголосовало — уникальные пользователи.</i>")
        for c in poll_camps:
            inst = session.query(BroadcastPollInstance).filter_by(campaign_id=c.id).count()
            voters = (
                session.query(PollVote.voter_telegram_id)
                .filter_by(campaign_id=c.id)
                .distinct()
                .count()
            )
            lines.append(f"· #{c.id}: доставлено ~{inst} · голосов от пользователей: {voters}")

    if deltas:
        avg_sec = sum(deltas) / len(deltas)
        lines.append(
            f"\n⏱️ Среднее до первого учтённого голоса: <b>{avg_sec / 60:.1f} мин</b> (по {len(deltas)} камп.)"
        )
    else:
        lines.append("\n⏱️ До первого голоса: — (голосов ещё не было)")

    lines.append("")
    lines.append("🖥️ <b>Логи и доступность API</b>")
    lines.append("· Структурированный журнал ошибок в БД не ведётся.")
    if os.path.isfile(_LOG_PATH):
        lm = os.path.getsize(_LOG_PATH) / (1024 * 1024)
        lines.append(f"· Размер <code>bot.log</code> на сервере: {lm:.2f} MB")
    else:
        lines.append("· Файл <code>bot.log</code> не найден")
    lines.append("· Uptime и средняя задержка Telegram здесь <b>не измерялись</b>.\n")

    # ----- D: методология -----
    lines.append("ℹ️ <b>Как читать этот отчёт</b>")
    lines.append("· «Активность» — наши эвенты в боте, не охват канала и не статистика Telegram.")
    lines.append("· Регистрация — дата первого известного нам входа (/start или оценка в БД).")
    lines.append("· Доля успешных рассылок — ответ API Telegram при отправке; не гарантирует прочтение.")
    lines.append("· Обращения в поддержку в БД не агрегируются.\n")

    # ----- E: сценарные и визуальные детали -----
    lines.append("📊 <b>Работы по статусам</b>")
    lines.append("<b>Индивидуальные</b>")
    for st, label in (
        ("not_done", "не выполнена"),
        ("not_submitted", "не сдана"),
        ("submitted", "сдана"),
    ):
        n = tc.get(st, 0)
        lines.append(f"· {label}: {n} ({round(100 * n / ttot, 1)}%)")
    lines.append("<b>Командные</b>")
    for st, label in (
        ("not_done", "не выполнена"),
        ("not_submitted", "не сдана"),
        ("submitted", "сдана"),
    ):
        n = ttc.get(st, 0)
        lines.append(f"· {label}: {n} ({round(100 * n / ttot2, 1)}%)")

    lines.append("\n📎 <b>Файлы</b>")
    lines.append(f"· Суммарный объём (известен): {bytes_sum / (1024 * 1024):.2f} MB")
    if subj_rows:
        lines.append(
            "· Топ предметов по файлам: "
            + ", ".join(f"{html.escape(n[:24])} ({c})" for n, c in subj_rows)
        )
    else:
        lines.append("· Топ предметов: —")
    if team_rows:
        lines.append(
            "· Топ бригад по файлам: "
            + ", ".join(f"{html.escape(n[:24])} ({c})" for n, c in team_rows)
        )
    else:
        lines.append("· Топ бригад: —")

    lines.append("\n👥 <b>Бригады</b>")
    lines.append(f"· Среднее число участников в бригаде: {avg_sz_f:.1f}")
    lines.append(f"· Командных работ «в работе» (не выполнена / не сдана): {open_tt}")

    lines.append("\n🕐 <b>Ритм активности</b> <i>(задачи + файлы, 90 дней)</i>")
    lines.append(f"· Часы суток (топ-3): {h_s}")
    lines.append(f"· Дни недели (топ-3): {d_s}")

    lines.append("\n💬 <b>Поддержка</b>")
    lines.append("· Тикеты в БД не хранятся — отдельной метрики обращений нет.")

    lines.append("\n🔧 <b>Технический снимок БД</b>")
    lines.append(
        f"· Строки: users {total_users}, tasks {session.query(Task).count()}, "
        f"team_tasks {session.query(TeamTask).count()}, files {session.query(File).count()}, "
        f"broadcasts {session.query(BroadcastCampaign).count()}"
    )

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

# Состояния для рассылки
class BroadcastStates(StatesGroup):
    waiting_for_message = State()
    waiting_for_user_id = State()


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
        username = user.username or f"id{user.telegram_id}"
        mark = "🔴" if user.is_blocked else "🟢"
        status_short = "не активен" if user.is_blocked else "активен"
        buttons.append([InlineKeyboardButton(
            text=f"{mark} {username} · {status_short}",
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
        "👑 <b>Админ-панель</b>\n\nВыберите действие:",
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
        "👑 <b>Админ-панель</b>\n\nВыберите действие:",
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
    
    text = "👥 <b>Список пользователей</b>\n\n"
    for i, user in enumerate(users, start=page * per_page + 1):
        status_line = "🔴 не активен (заблокирован)" if user.is_blocked else "🟢 активен"
        username = f"@{user.username}" if user.username else f"ID: {user.telegram_id}"
        tasks_count = session.query(Task).filter_by(user_id=user.id).count()
        text += f"{i}. {username}\n   {status_line}\n   работ: {tasks_count}\n"
    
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

    text = full[:4000]
    if len(full) > 4000:
        text += "\n\n<i>… обрезано (лимит Telegram).</i>"

    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="📊 Краткая статистика", callback_data="admin_stats")],
                [InlineKeyboardButton(text="◀️ Админ-меню", callback_data="admin_menu")],
            ]
        ),
    )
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

    text = "💻 <b>Системная информация</b>\n\n"
    text += f"⏱ Uptime: {uptime_days}д {uptime_hours}ч {uptime_minutes}м\n"
    text += f"💾 База данных: {db_size_mb:.2f} MB\n"
    text += f"👑 Администраторов: {len(ADMIN_IDS)}\n"
    text += "✅ Режим: рабочий"
    
    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
        ])
    )
    await callback.answer()


# ==================== РАССЫЛКА ====================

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
        "• <b>Опрос</b> — только опрос (Poll)",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📨 Обычная рассылка", callback_data="admin_broadcast_kind_regular")],
            [InlineKeyboardButton(text="📊 Рассылка опроса", callback_data="admin_broadcast_kind_poll")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")],
        ]),
    )
    await callback.answer()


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
    """Клавиатура отмены рассылки"""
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
    if broadcast_kind == "poll":
        return (
            "📊 Отправьте <b>опрос</b> (Poll): в поле ввода Telegram нажмите «Опрос» / Poll.\n\n"
            "<i>У каждого получателя будет свой экземпляр опроса.</i>\n\n"
            "<i>Отмена — кнопка ниже.</i>"
        )
    return (
        "📝 Отправьте контент рассылки:\n"
        "• текст;\n"
        "• фото или видео с подписью;\n"
        "• голосовое сообщение, видеокружок, файл, стикер;\n"
        "• пересланное сообщение.\n\n"
        "<i>Альбом из нескольких медиа здесь не поддерживается — отправляйте по одному сообщению.</i>\n\n"
        "<i>Отмена — кнопка «❌ Отменить рассылку» ниже.</i>\n\n"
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


@router.message(BroadcastStates.waiting_for_message)
async def broadcast_send(message: types.Message, state: FSMContext):
    """Отправка сообщения (всем или конкретному пользователю)"""
    if not is_admin(message.from_user.id):
        await message.answer("Нет доступа.")
        return

    if message.media_group_id is not None:
        await message.answer(
            "⚠️ Альбом из нескольких фото/видео приходит несколькими сообщениями, "
            "и рассылка повторилась бы несколько раз. Отправьте одно медиа или одно сообщение.",
            reply_markup=get_cancel_keyboard(),
        )
        return
    
    data = await state.get_data()
    target_user_id = data.get("target_user_id")
    broadcast_kind = data.get("broadcast_kind")

    if broadcast_kind == "poll" and message.poll is None:
        await message.answer(
            "Вы выбрали рассылку <b>опроса</b>. Отправьте сообщение с опросом "
            "(кнопка «Опрос» / Poll у поля ввода).",
            parse_mode="HTML",
            reply_markup=get_cancel_keyboard(),
        )
        return

    if broadcast_kind == "regular" and message.poll is not None:
        await message.answer(
            "Вы выбрали <b>обычную</b> рассылку — без опроса. "
            "Отмените и выберите «Рассылка опроса», если нужен опрос.",
            parse_mode="HTML",
            reply_markup=get_cancel_keyboard(),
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
            await state.clear()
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

    await state.clear()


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
    
    await state.clear()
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
