import traceback
import logging
from aiogram import Router, types
from aiogram.types import ErrorEvent
from config import ADMIN_IDS
from bot import bot

router = Router()
logger = logging.getLogger(__name__)


def get_user_friendly_error(error: Exception) -> str:
    """Преобразует техническую ошибку в понятное сообщение"""
    error_str = str(error).lower()
    
    # Сетевые ошибки
    if "timeout" in error_str or "timed out" in error_str:
        return "⏰ Превышено время ожидания ответа от Telegram. Попробуйте ещё раз."
    
    if "connection" in error_str or "connect" in error_str:
        return "🌐 Проблема с интернет-соединением. Проверьте подключение и попробуйте снова."
    
    if "ssl" in error_str:
        return "🔒 Проблема с безопасным соединением. Возможно, нужно включить VPN."
    
    # Ошибки базы данных
    if "database" in error_str or "sqlite" in error_str:
        return "💾 Ошибка базы данных. Администратор уже уведомлён."
    
    if "integrity" in error_str:
        return "📚 Такие данные уже существуют. Проверьте ввод."
    
    # Ошибки пользователя
    if "not found" in error_str:
        return "🔍 Данные не найдены. Возможно, они были удалены."
    
    if "permission" in error_str or "access" in error_str:
        return "🚫 У вас нет прав для этого действия."
    
    # Ошибки Telegram
    if "bot was blocked" in error_str:
        return "🚫 Пользователь заблокировал бота. Не удалось отправить сообщение."
    
    if "chat not found" in error_str:
        return "💬 Чат не найден. Возможно, пользователь удалил бота."
    
    if "message to delete not found" in error_str:
        return "🗑 Сообщение уже было удалено."
    
    if "query is too old" in error_str:
        return "⏳ Кнопка устарела. Пожалуйста, выполните действие заново."
    
    if "callback query" in error_str:
        return "🔄 Действие уже обработано. Обновите страницу."
    
    # Ошибки ввода
    if "invalid" in error_str or "value" in error_str:
        return "❌ Неверный формат данных. Проверьте ввод."
    
    # Общая ошибка
    return "❌ Произошла неизвестная ошибка. Администратор уже уведомлён. Попробуйте позже."


@router.errors()
async def error_handler(event: ErrorEvent):
    """Глобальный обработчик ошибок с понятными сообщениями"""
    error = event.exception
    error_type = type(error).__name__
    error_text = str(error)
    
    logger.error(f"Ошибка: {error_type}: {error_text}")
    logger.error(traceback.format_exc())
    
    # Получаем пользовательское сообщение
    user_message = get_user_friendly_error(error)
    
    # Отправляем админам подробную техническую информацию
    tech_error = (
        f"⚠️ <b>ТЕХНИЧЕСКАЯ ОШИБКА</b>\n\n"
        f"📌 Тип: {error_type}\n"
        f"📝 Текст: {error_text[:300]}\n\n"
        f"📋 <b>Traceback:</b>\n"
        f"<code>{traceback.format_exc()[-800:]}</code>"
    )
    
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, tech_error[:4000], parse_mode="HTML")
        except:
            pass
    
    # Отправляем пользователю понятное сообщение
    if hasattr(event, 'update') and event.update:
        if event.update.message:
            try:
                await event.update.message.answer(user_message)
            except:
                pass
        elif event.update.callback_query:
            try:
                await event.update.callback_query.answer(
                    user_message.replace("❌", "").strip(), 
                    show_alert=True
                )
            except:
                pass