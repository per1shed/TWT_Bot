# Деплой TWT Bot на сервер

## Что поднимается в Docker

| Сервис | Назначение |
|--------|------------|
| **db** | PostgreSQL 16 |
| **bot** | Telegram-бот (`python main.py`) |
| **api** | REST API (FastAPI + SQLAlchemy, та же БД) |
| **web** | React + nginx (`/api` → `api:8001`) |

Том **pgdata** — данные PostgreSQL. Том **twt_uploads** — файлы (`UPLOADS_DIR`).

### Где в compose указана БД

| Что | Где |
|-----|-----|
| Сервис PostgreSQL | `services.db` |
| Имя БД / пользователь / пароль | `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` в `.env` |
| Подключение бота и API | `DATABASE_URL=postgresql://...@db:5432/...` (хост **`db`** — имя сервиса в сети Docker) |
| Хранение данных | том `pgdata` → `/var/lib/postgresql/data` в контейнере |
| Порт с ноутбука | `ports: "${POSTGRES_PUBLISH_HOST}:${POSTGRES_PORT}:5432"` |

### Подключение с ноутбука (DBeaver, pgAdmin)

**Вариант A — SSH-туннель (рекомендуется, `POSTGRES_PUBLISH_HOST=127.0.0.1`):**

```bash
ssh -L 5432:127.0.0.1:5432 user@your-server
```

В клиенте: host `127.0.0.1`, port `5432`, database `twt_bot`, user/password из `.env`.

**Вариант B — напрямую по IP сервера:**

В `.env` задайте `POSTGRES_PUBLISH_HOST=0.0.0.0`, перезапустите compose, откройте порт `POSTGRES_PORT` в firewall. Host = IP VPS, остальное из `.env`.

## 1. DNS и `.env`

В корне проекта отредактируйте `.env`:

- `BOT_TOKEN`, `ADMIN_IDS`, `SUPPORT_GROUP_ID`
- `POSTGRES_PASSWORD` (надёжный пароль; в Docker `DATABASE_URL` соберётся из него автоматически)
- при необходимости домен и `CORS_ORIGINS` (по умолчанию twtweb.ru)

## 2. Запуск

```bash
docker compose build
docker compose up -d
docker compose logs -f bot
```

Проверки: `WEBAPP_URL/api/health` → `{"status":"ok"}`, бот отвечает на `/start`.

## 3. BotFather

Menu Button / Web App URL = значение `WEBAPP_URL` (только **HTTPS**).

## 4. HTTPS

Системный nginx на VPS слушает **80/443**. Контейнер `web` проброшен на **`127.0.0.1:8080`** (см. `docker-compose.yml`).

В конфиге nginx на хосте:

```nginx
proxy_pass http://127.0.0.1:8080;
```

См. `deploy/nginx-ssl.example.conf` — certbot или Caddy перед контейнером `web`.

## Перенос с SQLite

Если уже есть `TWT_Bot.db`:

```bash
# PostgreSQL должен быть запущен и пустой (свежий POSTGRES_DB)
SOURCE_DATABASE_URL=sqlite:///./TWT_Bot.db \
TARGET_DATABASE_URL=postgresql://twt:PASSWORD@localhost:5432/twt_bot \
python scripts/migrate_sqlite_to_postgres.py
```

Затем в `.env` укажите этот `DATABASE_URL` и запустите Docker.

## Локальная разработка

**PostgreSQL:**

```bash
export DATABASE_URL=postgresql://twt:password@127.0.0.1:5432/twt_bot
uvicorn webapp.backend.main:app --reload --port 8001  # из корня репозитория
python main.py
```

**SQLite** (без `DATABASE_URL`):

```bash
python main.py
uvicorn webapp.backend.main:app --reload --port 8001
```

## Переменные

| Переменная | Описание |
|------------|----------|
| `DATABASE_URL` | PostgreSQL (Docker/прод) |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | для сервиса `db` |
| `UPLOADS_DIR` | каталог загрузок |

Без `DATABASE_URL` бот и API используют **SQLite** (`TWT_Bot.db`) — только для разработки.
