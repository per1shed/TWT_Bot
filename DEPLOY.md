# Деплой StatusPro (Docker + PostgreSQL)

Бот запускается **только** через Docker Compose. База — **только PostgreSQL** (сервис `db`).

## Сервисы

| Сервис | Назначение |
|--------|------------|
| **db** | PostgreSQL 16 |
| **bot** | Telegram-бот (`python main.py`) |

Том **pgdata** — данные PostgreSQL.

Внутри сети Docker бот подключается так: `DATABASE_URL=postgresql://…@db:5432/…` (хост **`db`** задаётся в `docker-compose.yml`).

### Подключение к БД с ноутбука (DBeaver, pgAdmin)

**SSH-туннель** (рекомендуется, `POSTGRES_PUBLISH_HOST=127.0.0.1`):

```bash
ssh -L 5432:127.0.0.1:5432 user@your-server
```

В клиенте: host `127.0.0.1`, port `5432`, database / user / password из `.env`.

Либо в `.env` задайте `POSTGRES_PUBLISH_HOST=0.0.0.0`, откройте порт в firewall и подключайтесь по IP VPS.

## 1. `.env`

Скопируйте `.env.example` и заполните:

- `BOT_TOKEN`, `ADMIN_IDS`, `SUPPORT_GROUP_ID`
- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`

`DATABASE_URL` для контейнера `bot` подставляется из compose автоматически.

## 2. Запуск

```bash
docker compose build
docker compose up -d
docker compose logs -f bot
```

Проверка: бот отвечает на `/start`. В логах: `База данных готова (PostgreSQL)`, `Start polling`.

## 3. Обновление кода

```bash
docker compose up -d --build bot
```

## Переменные

| Переменная | Описание |
|------------|----------|
| `BOT_TOKEN` | токен бота |
| `WELCOME_STICKER` | стикер при `/start` (один file_id) |
| `MAIN_MENU_STICKERS` | стикеры при возврате «назад» в хаб (file_id через запятую; пусто — дефолтный набор) |
| `ADMIN_IDS` | Telegram id админов через запятую |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | учётные данные PostgreSQL |
| `POSTGRES_PORT`, `POSTGRES_PUBLISH_HOST` | проброс порта на хост |
