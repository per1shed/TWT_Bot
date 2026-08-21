import traceback
import logging
from html import escape
from aiogram import Router
from aiogram.types import ErrorEvent
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from config import ADMIN_IDS
from bot import bot
from handlers.subjects import build_hub_for_user
from main_menu_tracking import replace_main_menu_message
router = Router()
logger = logging.getLogger(__name__)

_fsm_storage = None


def configure_error_handler(storage):
    """Вызывать из main при создании Dispatcher — нужно для сброса FSM после ошибки."""
    global _fsm_storage
    _fsm_storage = storage


async def _clear_user_fsm(chat_id: int, user_id: int) -> None:
    if not _fsm_storage:
        return
    key = StorageKey(bot_id=bot.id, chat_id=chat_id, user_id=user_id)
    ctx = FSMContext(storage=_fsm_storage, key=key)
    await ctx.clear()


async def _send_error_recovery(chat_id: int, user_id: int, user_message: str) -> None:
    """Сообщение об ошибке + хаб предметов."""
    await _clear_user_fsm(chat_id, user_id)
    try:
        await bot.send_message(chat_id, user_message)
    except Exception:
        pass
    try:
        built = build_hub_for_user(user_id)
        if not built:
            return
        text, kb = built
        sent = await bot.send_message(
            chat_id,
            text,
            parse_mode="HTML",
            reply_markup=kb,
        )
        await replace_main_menu_message(user_id, sent.chat.id, sent.message_id)
    except Exception:
        pass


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
    if "database" in error_str or "postgresql" in error_str or "psycopg" in error_str:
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
    
    if "message is not modified" in error_str:
        return "ℹ️ Данные не изменились."
    
    if "can't parse entities" in error_str or "unsupported start tag" in error_str:
        return "⚠️ Сообщение содержит символы, которые Telegram не смог обработать."
    
    if "callback query" in error_str:
        return "🔄 Действие уже обработано. Обновите страницу."
    
    # Ошибки ввода
    if "invalid" in error_str or "value" in error_str:
        return "❌ Неверный формат данных. Проверьте ввод."
    
    # Общая ошибка
    return (
        "❌ Произошла ошибка. Администратор уведомлён и разбирается с проблемой."
    )


def extract_error_context(event: ErrorEvent) -> dict:
    """Собирает данные о пользователе и действии, вызвавшем ошибку."""
    context = {
        "update_type": "unknown",
        "user_id": None,
        "username": None,
        "full_name": None,
        "chat_id": None,
        "message_id": None,
        "action": None,
    }

    update = getattr(event, "update", None)
    if not update:
        return context

    if update.message:
        message = update.message
        context["update_type"] = "message"
        context["user_id"] = message.from_user.id if message.from_user else None
        context["username"] = message.from_user.username if message.from_user else None
        context["full_name"] = message.from_user.full_name if message.from_user else None
        context["chat_id"] = message.chat.id if message.chat else None
        context["message_id"] = message.message_id
        context["action"] = message.text or message.caption or f"<{message.content_type}>"
        return context

    if update.callback_query:
        callback = update.callback_query
        context["update_type"] = "callback_query"
        context["user_id"] = callback.from_user.id if callback.from_user else None
        context["username"] = callback.from_user.username if callback.from_user else None
        context["full_name"] = callback.from_user.full_name if callback.from_user else None
        context["chat_id"] = callback.message.chat.id if callback.message and callback.message.chat else None
        context["message_id"] = callback.message.message_id if callback.message else None
        context["action"] = callback.data
        return context

    return context


@router.errors()
async def error_handler(event: ErrorEvent):
    """Глобальный обработчик ошибок с понятными сообщениями"""
    error = event.exception
    error_type = type(error).__name__
    error_text = str(error)

    # Не считаем это критическими ошибками: типичные состояния Telegram API
    if isinstance(error, TelegramBadRequest):
        lowered = error_text.lower()
        ignorable = (
            "message is not modified",
            "query is too old",
            "query id is invalid",
            "message to edit not found",
            "can't parse entities",
            "unsupported start tag",
        )
        if any(item in lowered for item in ignorable):
            if hasattr(event, "update") and event.update and event.update.callback_query:
                try:
                    await event.update.callback_query.answer(
                        get_user_friendly_error(error).replace("❌", "").strip(),
                        show_alert=False
                    )
                except Exception:
                    pass
            elif hasattr(event, "update") and event.update and event.update.message:
                try:
                    await event.update.message.answer(get_user_friendly_error(error))
                except Exception:
                    pass
            logger.info(f"Ignored TelegramBadRequest: {error_text}")
            return True
    
    logger.error(f"Ошибка: {error_type}: {error_text}")
    logger.error(traceback.format_exc())
    
    # Получаем пользовательское сообщение
    user_message = get_user_friendly_error(error)
    ctx = extract_error_context(event)
    action_preview = (ctx["action"] or "n/a")[:500]
    
    # Отправляем админам подробную техническую информацию
    tech_error = (
        f"⚠️ <b>ТЕХНИЧЕСКАЯ ОШИБКА</b>\n\n"
        f"👤 <b>Пользователь:</b>\n"
        f"• ID: <code>{ctx['user_id']}</code>\n"
        f"• Username: @{escape(ctx['username']) if ctx['username'] else 'n/a'}\n"
        f"• Имя: {escape(ctx['full_name']) if ctx['full_name'] else 'n/a'}\n\n"
        f"🎯 <b>Контекст:</b>\n"
        f"• Тип апдейта: <code>{escape(str(ctx['update_type']))}</code>\n"
        f"• Chat ID: <code>{ctx['chat_id']}</code>\n"
        f"• Message ID: <code>{ctx['message_id']}</code>\n"
        f"• Действие: <code>{escape(action_preview)}</code>\n\n"
        f"📌 Тип: {error_type}\n"
        f"📝 Текст: {escape(error_text[:300])}\n\n"
        f"📋 <b>Traceback:</b>\n"
        f"<code>{escape(traceback.format_exc()[-800:])}</code>"
    )
    
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, tech_error[:4000], parse_mode="HTML")
        except:
            pass
    
    # Пользователю: уведомление об ошибке и сразу главное меню (сброс FSM)
    if hasattr(event, "update") and event.update:
        if event.update.message and event.update.message.chat:
            uid = event.update.message.from_user.id if event.update.message.from_user else None
            cid = event.update.message.chat.id
            if uid is not None:
                await _send_error_recovery(cid, uid, user_message)
        elif event.update.callback_query and event.update.callback_query.message:
            cb = event.update.callback_query
            uid = cb.from_user.id if cb.from_user else None
            cid = cb.message.chat.id if cb.message.chat else None
            if uid is not None and cid is not None:
                try:
                    await cb.answer(
                        "Произошла ошибка. См. сообщения в чате.",
                        show_alert=False,
                    )
                except Exception:
                    pass
                await _send_error_recovery(cid, uid, user_message)