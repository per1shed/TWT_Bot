import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(PROJECT_ROOT, "TWT_Bot.db")
WELCOME_STICKER = os.getenv("WELCOME_STICKER")

# Чтение ADMIN_IDS из .env
# Ожидаем строку вида: "8747990490,123456789,987654321"
ADMIN_IDS_STR = os.getenv("ADMIN_IDS", "")

# Преобразуем строку в список целых чисел
if ADMIN_IDS_STR:
    ADMIN_IDS = [int(id.strip()) for id in ADMIN_IDS_STR.split(",") if id.strip()]
else:
    ADMIN_IDS = []

# Для отладки (потом можно удалить)
print(f"✅ Загружено {len(ADMIN_IDS)} администраторов")
