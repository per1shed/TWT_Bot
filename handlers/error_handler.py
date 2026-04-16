import traceback
import logging
from aiogram import Router, types
from aiogram.types import ErrorEvent
from config import ADMIN_IDS
from bot import bot

router = Router()
logger = logging.getLogger(__name__)


@router.errors()
async def error_handler(event: ErrorEvent):
    """Глобальный обработчик ошибок"""
    error = event.exception
    logger.error(f"Ошибка: {error}")
    logger.error(traceback.format_exc())
    
    # Отправляем админам сообщение об ошибке
    error_text = f"⚠️ <b>ОШИБКА В БОТЕ</b>\n\n"
    error_text += f"<code>{str(error)[:500]}</code>\n\n"
    error_text += f"<b>Traceback:</b>\n<code>{traceback.format_exc()[-1000:]}</code>"
    
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, error_text[:4000], parse_mode="HTML")
        except:
            pass
    
    # Отправляем пользователю вежливое сообщение, если есть update
    if hasattr(event, 'update') and event.update:
        if event.update.message:
            try:
                await event.update.message.answer(
                    "❌ Произошла ошибка. Администратор уже уведомлён.\n"
                    "Пожалуйста, попробуйте позже или обратитесь в поддержку."
                )
            except:
                pass
        elif event.update.callback_query:
            try:
                await event.update.callback_query.answer(
                    "❌ Произошла ошибка", 
                    show_alert=True
                )
            except:
                pass