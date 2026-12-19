# Medialive CRM/ERP v2

Новая система рядом с текущим продом. Старый `dashboard.html` не используется.

Стек: FastAPI + PostgreSQL 16 + Redis/ARQ, фронтенд React 19 + Vite собирается в статику. В рантайме Nginx отдаёт файлы, Node не нужен.

## Архитектура

- Один владелец на старте: логин/email + пароль из env, bcrypt, JWT в httpOnly cookie. В `users.role` есть задел под мультипользователей.
- Сделки, компании, контакты, единая лента `messages` с ключом `(channel, external_message_id)`.
- Канбан, карточка сделки 2 колонки, почта `info@`, Max/Telegram через bridge, калькулятор КП.
- `FileStorage`: локальный диск `/data/storage/deals/<deal_id>/...`. Яндекс Диск — отдельный провайдер, выключен по умолчанию.
- Интеграции Т-Банк, Bidzaar, Диадок включаются в Настройки → Интеграции.

Профит экрана = цена экрана без НДС − закупка экрана без НДС. Каркас всегда вычитается как затрата сделки. Сумма сделки = сумма КП без НДС.

## Локальный запуск

```bash
cd v2/backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
export DATABASE_URL=postgresql+asyncpg://medialive:medialive@localhost:5432/medialive_v2
export SECRET_KEY=dev-secret-key-change-me-32chars!!
export ADMIN_PASSWORD=change-me-now-12
export STORAGE_DIR=/tmp/medialive-v2-storage
uvicorn app.main:app --port 8020

cd ../frontend
npm install
npm run dev
```

Схема обновляется через Alembic, без пересоздания базы:

```bash
cd v2/backend
alembic upgrade head
```

На уже поднятой базе, созданной через `create_all`, старт приложения сам ставит ревизию и докатывает `0002_modules`.

Проверки: `pytest` в `v2/backend`, `npm run build` в `v2/frontend`.

## Миграция из v1

```bash
V1_DATABASE_URL=postgresql+asyncpg://... \
V2_DATABASE_URL=postgresql+asyncpg://... \
python v2/backend/scripts/migrate_from_v1.py
```

Скрипт идемпотентный: повторный запуск обновляет те же UUID.

## FirstVDS, рядом с продом

Текущий прод слушает `127.0.0.1:8010`. v2 поднимается отдельно:

```bash
cp v2/.env.example v2/.env
# заполнить секреты
docker compose -f docker-compose.v2.yml up -d --build
curl -fsS http://127.0.0.1:8020/health
```

Переключение `crm.medialive.ru` без даунтайма:

1. Снять дамп v1 и прогнать `migrate_from_v1.py`.
2. Собрать фронт: `cd v2/frontend && npm run build`, скопировать `dist/` в `/opt/medialive-crm-v2/frontend`.
3. Положить `v2/deploy/nginx-crm.medialive.ru.v2.conf` вместо текущего vhost.
4. `nginx -t && systemctl reload nginx`.

Откат: вернуть прежний vhost на `127.0.0.1:8010` и reload Nginx. База v1 не изменяется.

Ориентир по памяти на 1.8 ГБ: Postgres ~256 МБ, Redis ~48 МБ, backend ~384 МБ, worker ~192 МБ, Nginx со статикой почти 0.
