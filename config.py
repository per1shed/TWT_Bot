import os
import sys

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()
APP_ENV = (os.getenv("APP_ENV") or "production").strip().lower()
APP_VERSION = (os.getenv("APP_VERSION") or os.getenv("IMAGE_TAG") or "").strip() or None
WELCOME_STICKER = os.getenv("WELCOME_STICKER")
# Стикеры главного меню (возврат «назад»): file_id через запятую. Пусто → дефолтный набор в коде.
MAIN_MENU_STICKERS = (os.getenv("MAIN_MENU_STICKERS") or "").strip()

if not DATABASE_URL:
    print(
        "❌ Задайте DATABASE_URL (PostgreSQL). Бот рассчитан на запуск через Docker Compose.",
        file=sys.stderr,
    )
    sys.exit(1)
if not DATABASE_URL.startswith(("postgresql://", "postgresql+psycopg2://")):
    print(
        "❌ DATABASE_URL должен быть PostgreSQL "
        "(postgresql://… или postgresql+psycopg2://…). SQLite не поддерживается.",
        file=sys.stderr,
    )
    sys.exit(1)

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
print(f"✅ Стикер приветствия: {'установлен' if WELCOME_STICKER else 'дефолт'}")
print(
    f"✅ Стикеры главного меню: "
    f"{'из .env' if MAIN_MENU_STICKERS else 'дефолтный набор'}"
)
print(f"✅ Группа поддержки: {'настроена' if SUPPORT_GROUP_ID else 'не настроена'}")
