# bot.py - максимально простой экземпляр бота
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from config import BOT_TOKEN
import logging

logger = logging.getLogger(__name__)

# Создаем бота стандартным способом
bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode="HTML")
)

async def close_bot():
    """Закрывает сессию бота"""
    try:
        await bot.session.close()
        logger.info("❌ Сессия бота закрыта")
    except Exception as e:
        logger.error(f"Ошибка при закрытии сессии бота: {e}")

async def log_bot_info():
    """Выводит информацию о боте"""
    try:
        me = await bot.get_me()
        logger.info(f"🤖 Бот: {me.full_name} (@{me.username})")
        logger.info(f"🆔 ID бота: {me.id}")
    except Exception as e:
        logger.error(f"Не удалось получить информацию о боте: {e}")
