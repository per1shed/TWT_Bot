import asyncio
import logging
import time
from aiogram import Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand
from handlers import start, subjects, tasks, admin, settings, analytics
from bot import bot, close_bot, log_bot_info
from handlers.middlewares import BlockCheckMiddleware, LatestUiKeyboardMiddleware
from handlers.error_handler import router as error_router, configure_error_handler
from premium_emoji import init_premium_emoji

# Время запуска бота для uptime (для /admin uptime)
start_time = time.time()
admin.start_time = start_time

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('bot.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

BOT_COMMANDS = [
    BotCommand(command="start", description="Список предметов"),
    BotCommand(command="settings", description="Настройки, FAQ, поддержка"),
    BotCommand(command="reset", description="Сбросить все данные"),
    BotCommand(command="admin", description="Админ-панель"),
]


async def main():
    print("🚀 Запуск StatusPro...")

    await log_bot_info()

    await init_premium_emoji(bot)

    await bot.set_my_commands(BOT_COMMANDS)
    logger.info("Команды меню бота обновлены: /start, /settings, /reset, /admin")

    dp = Dispatcher(storage=MemoryStorage())
    configure_error_handler(dp.storage)
    dp.message.middleware(BlockCheckMiddleware())
    dp.message.middleware(LatestUiKeyboardMiddleware())
    dp.callback_query.middleware(BlockCheckMiddleware())

    dp.include_router(subjects.router)
    dp.include_router(tasks.router)
    dp.include_router(settings.router)
    dp.include_router(analytics.router)
    dp.include_router(admin.router)
    dp.include_router(start.router)
    dp.include_router(error_router)

    print("✅ Бот готов к работе!")
    print("=" * 50)

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    except KeyboardInterrupt:
        print("\n⏸️ Бот остановлен")
    finally:
        await close_bot()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n❌ Программа завершена")
