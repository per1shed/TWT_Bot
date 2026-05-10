"""Учёт сообщения с главным меню: убрать дубль после рассылки и т.п."""
from models import SessionLocal, User
from bot import bot

MAIN_MENU_MESSAGE_TEXT = "📋 Главное меню:"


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


async def replace_main_menu_message(
    telegram_user_id: int,
    chat_id: int,
    new_message_id: int,
) -> None:
    """
    Зафиксировать новое сообщение главного меню. Если в чате уже было другое
    сообщение с главным меню — удалить его (например, рассылка → кнопка «Главное меню»).
    """
    session = SessionLocal()
    try:
        user = session.query(User).filter_by(telegram_id=telegram_user_id).first()
        if not user:
            return
        old_id = user.main_menu_message_id
        if old_id is not None and old_id != new_message_id:
            try:
                await bot.delete_message(chat_id=chat_id, message_id=old_id)
            except Exception:
                pass
        user.main_menu_message_id = new_message_id
        session.commit()
    finally:
        session.close()
