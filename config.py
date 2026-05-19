import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(PROJECT_ROOT, "TWT_Bot.db")
DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip() or None
APP_ENV = (os.getenv("APP_ENV") or "development").strip().lower()
APP_VERSION = (os.getenv("APP_VERSION") or os.getenv("IMAGE_TAG") or "").strip() or None
UPLOADS_DIR = (os.getenv("UPLOADS_DIR") or os.path.join(PROJECT_ROOT, "uploads")).strip()
WELCOME_STICKER = os.getenv("WELCOME_STICKER")

# Чтение ADMIN_IDS из .env
ADMIN_IDS_STR = os.getenv("ADMIN_IDS", "")
if ADMIN_IDS_STR:
    ADMIN_IDS = [int(id.strip()) for id in ADMIN_IDS_STR.split(",") if id.strip()]
else:
    ADMIN_IDS = []

# Чтение SUPPORT_GROUP_ID из .env
SUPPORT_GROUP_ID_STR = os.getenv("SUPPORT_GROUP_ID", "")
if SUPPORT_GROUP_ID_STR:
    SUPPORT_GROUP_ID = int(SUPPORT_GROUP_ID_STR)
else:
    SUPPORT_GROUP_ID = None

print(f"✅ Загружено {len(ADMIN_IDS)} администраторов")
print(f"✅ Стикер приветствия: {'установлен' if WELCOME_STICKER else 'не установлен'}")
print(f"✅ Группа поддержки: {'настроена' if SUPPORT_GROUP_ID else 'не настроена'}")
