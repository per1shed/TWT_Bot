from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery
from typing import Callable, Dict, Any, Awaitable
from models import SessionLocal, User


class BlockCheckMiddleware(BaseMiddleware):
    """Middleware для проверки блокировки пользователя"""
    
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        # Получаем user_id из разных типов событий
        user_id = None
        if isinstance(event, Message):
            user_id = event.from_user.id
        elif isinstance(event, CallbackQuery):
            user_id = event.from_user.id
        
        if user_id:
            session = SessionLocal()
            user = session.query(User).filter_by(telegram_id=user_id).first()
            if user and user.is_blocked:
                if isinstance(event, Message):
                    await event.answer("⛔ Вы заблокированы. Обратитесь к администратору.")
                elif isinstance(event, CallbackQuery):
                    await event.answer("⛔ Вы заблокированы", show_alert=True)
                session.close()
                return
            session.close()
        
        return await handler(event, data)