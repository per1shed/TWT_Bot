"""Учёт сообщения с главным меню: убрать дубль после рассылки и т.п."""
import asyncio
from typing import Optional

from aiogram.exceptions import TelegramBadRequest

from models import SessionLocal, User
from bot import bot

MAIN_MENU_MESSAGE_TEXT = "📋 Главное меню:"


def telegram_bad_request_is_not_modified(exc: BaseException) -> bool:
    """Тот же текст/клавиатура — не считать ошибкой и не пересоздавать сообщение."""
    if not isinstance(exc, TelegramBadRequest):
        return False
    return "message is not modified" in str(exc).lower()


def clear_main_menu_message_id(telegram_user_id: int) -> None:
    """Сообщение больше не показывает главное меню (тот же message_id перерисован в другой экран)."""
    session = SessionLocal()
    try:
        user = session.query(User).filter_by(telegram_id=telegram_user_id).first()
        if user and user.main_menu_message_id is not None:
            user.main_menu_message_id = None
            session.commit()
    finally:
        session.close()


async def _delete_message_retry(chat_id: int, message_id: int) -> None:
    for attempt in range(3):
        try:
            await bot.delete_message(chat_id=chat_id, message_id=message_id)
            return
        except Exception:
            if attempt < 2:
                await asyncio.sleep(0.12)


async def replace_main_menu_message(
    telegram_user_id: int,
    chat_id: int,
    new_message_id: int,
    *,
    fallback_delete_message_id: Optional[int] = None,
) -> None:
    """
    Зафиксировать новое сообщение главного меню. Если в чате уже было другое
    сообщение с главным меню — удалить его (например, рассылка → кнопка «Главное меню»).
    Повторяем попытку удаления, чтобы не оставалось двух подряд одинаковых «📋 Главное меню:».
    """
    session = SessionLocal()
    try:
        user = session.query(User).filter_by(telegram_id=telegram_user_id).first()
        if not user:
            return
        old_id = user.main_menu_message_id
        if old_id is not None and old_id != new_message_id:
            await _delete_message_retry(chat_id, old_id)
        if fallback_delete_message_id is not None and fallback_delete_message_id != new_message_id:
            await _delete_message_retry(chat_id, fallback_delete_message_id)
        user.main_menu_message_id = new_message_id
        session.commit()
    finally:
        session.close()
