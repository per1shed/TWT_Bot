# main.py - главный файл для запуска бота
import asyncio
import logging
import time
from aiogram import Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from handlers import start, subjects, tasks, team, reset, files, admin, team_files
from handlers.reminder import check_reminders, reminder_router, check_reminders, reminder_router
from bot import bot, close_bot, log_bot_info

# Время запуска бота для uptime
start_time = time.time()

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

# Сохраняем start_time в глобальную переменную для доступа из admin
import handlers.admin
handlers.admin.start_time = start_time

async def main():
    print("🚀 Запуск TWT Bot...")
    
    # Выводим информацию о боте
    await log_bot_info()
    
    # Создаем диспетчер
    dp = Dispatcher(storage=MemoryStorage())
    
    # Подключаем все роутеры (ВАЖНО: files должен быть перед subjects!)
    dp.include_router(start.router)
    dp.include_router(files.router)  # ← СНАЧАЛА files
    dp.include_router(subjects.router)
    dp.include_router(tasks.router)
    dp.include_router(team.router)
    dp.include_router(reset.router)
    dp.include_router(admin.router)
    dp.include_router(reminder_router)
    dp.include_router(team_files.router)

    
    print("✅ Бот готов к работе!")
    print("=" * 50)
    
    # Запускаем фоновую проверку напоминаний
    asyncio.create_task(check_reminders())
    print("⏰ Система напоминаний запущена!")
    
    try:
        # Очищаем webhook и запускаем polling
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    except KeyboardInterrupt:
        print("\n👋 Бот остановлен")
    finally:
        await close_bot()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n👋 Программа завершена")
