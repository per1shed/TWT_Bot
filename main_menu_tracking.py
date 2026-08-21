"""Учёт активного UI-сообщения бота (хаб / экран с inline-кнопками).

При смене экрана старое сообщение либо теряет клавиатуру, либо удаляется —
чтобы не оставались «живые» кнопки под устаревшим текстом.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Literal, Optional

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InlineKeyboardMarkup

from models import SessionLocal, User
from bot import bot

logger = logging.getLogger(__name__)

# Telegram: чтобы снять inline-кнопки, нужен пустой markup.
# reply_markup=None aiogram опускает в запросе — клавиатура остаётся.
EMPTY_INLINE_KEYBOARD = InlineKeyboardMarkup(inline_keyboard=[])


def telegram_bad_request_is_not_modified(exc: BaseException) -> bool:
    if not isinstance(exc, TelegramBadRequest):
        return False
    return "message is not modified" in str(exc).lower()


async def _strip_keyboard(chat_id: int, message_id: int) -> bool:
    """Убрать inline-кнопки у сообщения. True — удалось или уже пусто."""
    try:
        await bot.edit_message_reply_markup(
            chat_id=chat_id,
            message_id=message_id,
            reply_markup=EMPTY_INLINE_KEYBOARD,
        )
        return True
    except TelegramBadRequest as e:
        text = str(e).lower()
        if "message is not modified" in text or "message to edit not found" in text:
            return True
        logger.warning("strip keyboard failed chat=%s msg=%s: %s", chat_id, message_id, e)
        return False
    except Exception as e:
        logger.warning("strip keyboard failed chat=%s msg=%s: %s", chat_id, message_id, e)
        return False


async def _delete_message_retry(chat_id: int, message_id: int) -> bool:
    for attempt in range(3):
        try:
            await bot.delete_message(chat_id=chat_id, message_id=message_id)
            return True
        except Exception:
            if attempt < 2:
                await asyncio.sleep(0.12)
    return False


async def retire_ui_message(
    chat_id: int,
    message_id: int,
    *,
    mode: Literal["strip", "delete"] = "strip",
) -> None:
    """Деактивировать старый UI: снять кнопки и опционально удалить сообщение."""
    await _strip_keyboard(chat_id, message_id)
    if mode == "delete":
        await _delete_message_retry(chat_id, message_id)


async def dismiss_active_ui_message(
    telegram_user_id: int,
    chat_id: int,
    *,
    mode: Literal["strip", "delete"] = "strip",
) -> None:
    """Снять кнопки (или удалить) у текущего активного UI и очистить трекинг."""
    session = SessionLocal()
    try:
        user = session.query(User).filter_by(telegram_id=telegram_user_id).first()
        if not user or user.main_menu_message_id is None:
            return
        old_id = int(user.main_menu_message_id)
        user.main_menu_message_id = None
        session.commit()
    finally:
        session.close()

    await retire_ui_message(chat_id, old_id, mode=mode)


async def set_active_ui_message(
    telegram_user_id: int,
    chat_id: int,
    new_message_id: int,
    *,
    old_mode: Literal["strip", "delete", "keep"] = "strip",
    fallback_retire_message_id: Optional[int] = None,
) -> None:
    """
    Зафиксировать новое активное UI-сообщение.
    Предыдущее (если другое) деактивируется: strip / delete.
    """
    session = SessionLocal()
    try:
        user = session.query(User).filter_by(telegram_id=telegram_user_id).first()
        if not user:
            return
        old_id = int(user.main_menu_message_id) if user.main_menu_message_id else None
        user.main_menu_message_id = new_message_id
        session.commit()
    finally:
        session.close()

    if old_id is not None and old_id != new_message_id and old_mode != "keep":
        await retire_ui_message(chat_id, old_id, mode=old_mode)

    if (
        fallback_retire_message_id is not None
        and fallback_retire_message_id != new_message_id
        and fallback_retire_message_id != old_id
    ):
        await retire_ui_message(chat_id, fallback_retire_message_id, mode="delete")


async def replace_main_menu_message(
    telegram_user_id: int,
    chat_id: int,
    new_message_id: int,
    *,
    fallback_delete_message_id: Optional[int] = None,
) -> None:
    """Совместимость: новое UI-сообщение, старое — strip + delete."""
    await set_active_ui_message(
        telegram_user_id,
        chat_id,
        new_message_id,
        old_mode="delete",
        fallback_retire_message_id=fallback_delete_message_id,
    )


async def track_edited_ui_message(
    telegram_user_id: int,
    chat_id: int,
    message_id: int,
) -> None:
    """Тот же message_id перерисован (edit) — просто обновить трекинг без retire."""
    await set_active_ui_message(
        telegram_user_id,
        chat_id,
        message_id,
        old_mode="keep",
    )


async def answer_with_active_ui(
    message,
    text: str,
    **kwargs,
):
    """
    Ответ бота с соблюдением правила: inline-кнопки только у крайнего UI.
    Если есть reply_markup — снимаем кнопки со старого UI и трекаем новое.
    Если клавиатуры нет — снимаем кнопки со старого UI (оно больше не крайнее).
    """
    sent = await message.answer(text, **kwargs)
    uid = message.from_user.id if message.from_user else None
    if not uid:
        return sent
    markup = kwargs.get("reply_markup")
    if markup is not None:
        await set_active_ui_message(
            uid,
            sent.chat.id,
            sent.message_id,
            old_mode="strip",
        )
    else:
        await dismiss_active_ui_message(uid, sent.chat.id, mode="strip")
    return sent
