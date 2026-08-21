# StatusPro

Telegram-бот для учёбы: предметы, работы и статусы.

Работает **только через Docker** с **PostgreSQL**.

## Возможности

- Список предметов с прогрессом (`/start`)
- Работы и статусы: 🔴 не выполнена · 🟡 не сдана · 🟢 сдана
- `/settings` — FAQ, поддержка, сброс данных
- `/admin` — панель администратора

## Запуск

```bash
cp .env.example .env   # если ещё нет .env
# заполните BOT_TOKEN, ADMIN_IDS, POSTGRES_PASSWORD

docker compose up -d --build
docker compose logs -f bot
```

Подробности: [DEPLOY.md](DEPLOY.md).
