from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery
from typing import Callable, Dict, Any, Awaitable
from models import SessionLocal, User
from sqlalchemy.exc import OperationalError
from main_menu_tracking import dismiss_active_ui_message


class BlockCheckMiddleware(BaseMiddleware):
    """Middleware для проверки блокировки пользователя"""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        user_id = None
        if isinstance(event, Message):
            user_id = event.from_user.id
        elif isinstance(event, CallbackQuery):
            user_id = event.from_user.id

        if user_id:
            session = SessionLocal()
            try:
                user = session.query(User).filter_by(telegram_id=user_id).first()
                if user and user.is_blocked:
                    if isinstance(event, Message):
                        await event.answer("⛔ Вы заблокированы. Обратитесь к администратору.")
                    elif isinstance(event, CallbackQuery):
                        await event.answer("⛔ Вы заблокированы", show_alert=True)
                    return
            except OperationalError:
                pass
            finally:
                session.close()

        return await handler(event, data)


class LatestUiKeyboardMiddleware(BaseMiddleware):
    """
    Inline-кнопки только у крайнего UI в личке.
    Сообщения в группах (в т.ч. поддержка) не трогают трекинг личного чата —
    иначе ответ админа в группе сбрасывал main_menu_message_id и клавиатура
    хаба у пользователя оставалась.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        if (
            isinstance(event, Message)
            and event.from_user
            and event.chat
            and event.chat.type == "private"
        ):
            await dismiss_active_ui_message(
                event.from_user.id,
                event.chat.id,
                mode="strip",
            )
        return await handler(event, data)
