import os

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(PROJECT_ROOT, "TWT_Bot.db")

# postgresql://user:pass@db:5432/twt_bot — для Docker; пусто = SQLite (файл выше)
DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip() or None

APP_ENV = (os.getenv("APP_ENV") or "development").strip().lower()
APP_VERSION = (os.getenv("APP_VERSION") or os.getenv("IMAGE_TAG") or "").strip() or None
UPLOADS_DIR = (os.getenv("UPLOADS_DIR") or os.path.join(PROJECT_ROOT, "uploads")).strip()

WELCOME_STICKER = os.getenv("WELCOME_STICKER")

ADMIN_IDS_STR = os.getenv("ADMIN_IDS", "")
if ADMIN_IDS_STR:
    ADMIN_IDS = [int(x.strip()) for x in ADMIN_IDS_STR.split(",") if x.strip()]
else:
    ADMIN_IDS = []

SUPPORT_GROUP_ID_STR = os.getenv("SUPPORT_GROUP_ID", "")
SUPPORT_GROUP_ID = int(SUPPORT_GROUP_ID_STR) if SUPPORT_GROUP_ID_STR else None
