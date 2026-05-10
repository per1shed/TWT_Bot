"""Аналитика рассылок и голосов в опросах (только для администраторов)."""
import html
import json
from datetime import datetime

from aiogram import Router, types
from aiogram.types import PollAnswer, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy.orm import Session

from config import ADMIN_IDS
from msk_time import format_datetime_msk
from models import (
    SessionLocal,
    User,
    BroadcastCampaign,
    BroadcastPollInstance,
    PollVote,
)

router = Router()
LOG_PAGE_SIZE = 6


def _is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


@router.poll_answer()
async def register_poll_vote(answer: PollAnswer) -> None:
    """Сохраняем голос для рассылочного опроса (Telegram шлёт только неанонимные опросы)."""
    session = SessionLocal()
    try:
        inst = session.query(BroadcastPollInstance).filter_by(poll_id=answer.poll_id).first()
        if not inst:
            return

        payload = json.dumps(list(answer.option_ids))
        existing = session.query(PollVote).filter_by(
            campaign_id=inst.campaign_id,
            voter_telegram_id=answer.user.id,
        ).first()

        if existing:
            existing.option_ids_json = payload
            existing.updated_at = datetime.utcnow()
            existing.poll_id = answer.poll_id
        else:
            session.add(
                PollVote(
                    campaign_id=inst.campaign_id,
                    poll_id=answer.poll_id,
                    voter_telegram_id=answer.user.id,
                    option_ids_json=payload,
                )
            )
        session.commit()
    except Exception:
        session.rollback()
    finally:
        session.close()


def _campaign_row(c: BroadcastCampaign) -> str:
    when = format_datetime_msk(c.created_at) if c.created_at else "?"
    kind = "📊 опрос" if c.kind == "poll" else "📨 рассылка"
    prev = c.content_summary or "—"
    if len(prev) > 42:
        prev = prev[:40] + "…"
    return f"#{c.id} • {when} • {kind}\n   {prev}"


@router.callback_query(lambda c: c.data.startswith("admin_broadcast_log_"))
async def broadcastcampaign_log(callback: types.CallbackQuery):
    """Журнал рассылок с пагинацией (admin_broadcast_log_PAGE)."""
    if not _is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return

    try:
        page = int(callback.data.rsplit("_", 1)[-1])
    except ValueError:
        page = 0

    session = SessionLocal()
    try:
        total = session.query(BroadcastCampaign).count()
        pages = max((total + LOG_PAGE_SIZE - 1) // LOG_PAGE_SIZE, 1)
        page = max(0, min(page, pages - 1))
        offset = page * LOG_PAGE_SIZE
        items = (
            session.query(BroadcastCampaign)
            .order_by(BroadcastCampaign.created_at.desc())
            .offset(offset)
            .limit(LOG_PAGE_SIZE)
            .all()
        )
    finally:
        session.close()

    lines = ["📋 <b>Журнал рассылок</b>", f"Стр. {page + 1}/{pages} · записей: {total}\n"]
    if not items:
        lines.append("<i>Пока нет рассылок.</i>")
    else:
        for c in items:
            lines.append(html.escape(_campaign_row(c)))

    text = "\n".join(lines)
    nav_row = []
    if page > 0:
        nav_row.append(
            InlineKeyboardButton(text="◀️ Пред.", callback_data=f"admin_broadcast_log_{page - 1}")
        )
    nav_row.append(InlineKeyboardButton(text=f"{page + 1}/{pages}", callback_data="ignore"))
    if page < pages - 1:
        nav_row.append(
            InlineKeyboardButton(text="След. ▶️", callback_data=f"admin_broadcast_log_{page + 1}")
        )

    kb_rows = []
    for c in items:
        label = f"📋 #{c.id}"
        if c.kind == "poll":
            label = f"📊 #{c.id} опрос"
        kb_rows.append(
            [InlineKeyboardButton(text=label, callback_data=f"admin_broadcast_detail_{c.id}")]
        )
    if nav_row:
        kb_rows.append(nav_row)
    kb_rows.append(
        [
            InlineKeyboardButton(text="◀️ К статистике", callback_data="admin_stats"),
            InlineKeyboardButton(text="👑 Админ-меню", callback_data="admin_menu"),
        ]
    )

    await callback.message.edit_text(
        text[:4000],
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows),
    )
    await callback.answer()


def _format_campaign_detail(session: Session, c: BroadcastCampaign) -> str:
    when = format_datetime_msk(c.created_at) if c.created_at else "?"
    target = "всем активным" if c.target == "all" else "одному"
    tgt = ""
    if c.target == "single" and c.target_user_telegram_id:
        tgt = f"\nПолучатель ID: <code>{c.target_user_telegram_id}</code>"

    parts = [
        f"📌 <b>Кампания #{c.id}</b>",
        f"Время: {when}",
        f"Админ ID: <code>{c.admin_telegram_id}</code>",
        f"Цель: {html.escape(target)}{tgt}",
        f"Доставка: ✅ {c.sent_ok} · ⚠️ {c.sent_fail}",
    ]
    if c.sent_fail:
        parts.append(
            "<i>«Ошибки» — отказы Telegram при доставке конкретному пользователю "
            "(бот заблокирован, не нажимали /start и т.п.), а не поломка фото/медиа.</i>"
        )
    parts.extend(
        [
            "",
            "<b>Содержание</b>",
            html.escape(c.content_summary or "—"),
        ]
    )

    if c.kind != "poll":
        return "\n".join(parts)

    options = []
    if c.poll_options_json:
        try:
            options = json.loads(c.poll_options_json)
        except json.JSONDecodeError:
            options = []

    parts.append("")
    parts.append(f"<b>Вопрос</b>\n{html.escape(c.poll_question or '—')}")
    parts.append(
        "<i>У получателей к вопросу добавлена пометка времени по МСК (если помещается в лимит 300 симв.).</i>"
    )
    parts.append(f"Тип: {html.escape(c.poll_type or 'regular')}")
    inst_n = session.query(BroadcastPollInstance).filter_by(campaign_id=c.id).count()
    parts.append(f"Экземпляров опроса (доставлено): {inst_n}")

    votes = session.query(PollVote).filter_by(campaign_id=c.id).order_by(PollVote.updated_at.desc()).all()
    n_opt = len(options)
    counts = [0] * max(n_opt, 1)

    for v in votes:
        try:
            idxs = json.loads(v.option_ids_json)
            for i in idxs:
                if isinstance(i, int) and 0 <= i < len(counts):
                    counts[i] += 1
        except (json.JSONDecodeError, TypeError):
            continue

    parts.append("")
    parts.append(f"<b>Голосов учтено</b>: {len(votes)} (уникальных пользователей)")
    parts.append("<i>Считаются только неанонимные опросы; рассылка отправляет опрос как неанонимный для аналитики.</i>")
    parts.append("")
    parts.append("<b>Сводка по вариантам</b>")
    if not options:
        parts.append("—")
    else:
        for i, opt in enumerate(options):
            cnt = counts[i] if i < len(counts) else 0
            parts.append(f"· {html.escape(opt)} — <b>{cnt}</b>")

    parts.append("")
    parts.append("<b>Кто как проголосовал</b>")
    if not votes:
        parts.append("<i>Пока нет голосов или опрос только что отправлен.</i>")
    else:
        max_lines = 40
        for idx_v, v in enumerate(votes):
            if idx_v >= max_lines:
                parts.append(f"<i>… и ещё {len(votes) - max_lines}</i>")
                break
            u = session.query(User).filter_by(telegram_id=v.voter_telegram_id).first()
            uname = f"@{u.username}" if u and u.username else f"id {v.voter_telegram_id}"
            try:
                idxs = json.loads(v.option_ids_json)
                picked = [options[i] for i in idxs if isinstance(i, int) and 0 <= i < len(options)]
                picked_s = ", ".join(html.escape(x) for x in picked) if picked else "—"
            except (json.JSONDecodeError, TypeError, IndexError):
                picked_s = html.escape(str(v.option_ids_json))
            when_v = format_datetime_msk(v.updated_at) if v.updated_at else ""
            parts.append(f"• {html.escape(uname)} → {picked_s} <i>({when_v})</i>")

    return "\n".join(parts)


@router.callback_query(lambda c: c.data.startswith("admin_broadcast_detail_"))
async def broadcastcampaign_detail(callback: types.CallbackQuery):
    if not _is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return

    try:
        cid = int(callback.data.split("_")[-1])
    except (ValueError, IndexError):
        await callback.answer("Неверный id", show_alert=True)
        return

    session = SessionLocal()
    try:
        c = session.query(BroadcastCampaign).filter_by(id=cid).first()
        if not c:
            await callback.answer("Запись не найдена", show_alert=True)
            return
        text = _format_campaign_detail(session, c)
    finally:
        session.close()

    await callback.message.edit_text(
        text[:4000],
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="📋 Журнал", callback_data="admin_broadcast_log_0")],
                [InlineKeyboardButton(text="👑 Админ-меню", callback_data="admin_menu")],
            ]
        ),
    )
    await callback.answer()
