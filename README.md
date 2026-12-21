# Medialive CRM

ERP для продажи, монтажа и проката LED-экранов. Бренд пишется **Medialive**.
Прод: `crm.medialive.ru`. Сам деплой этим репозиторием на сервер не выполняется:
на VPS запускается `deploy/deploy.sh`.

## Локально

```bash
cp .env.example .env
docker compose up --build
docker compose exec backend python -m app.seed
```

Интерфейс: `http://localhost:8000`. Первый администратор создаётся из `ADMIN_EMAIL` /
`ADMIN_PASSWORD` (не короче 12 символов) либо кнопкой «Первый запуск».
Демо-контрагент «Северная витрина» появляется только при `SEED_DEMO=1`.

Без Docker: Python 3.12, Node.js 22 (для сборки фронтенда), PostgreSQL, Redis.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
cd frontend && npm install && npm run build && cd ..
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload
```

Фронтенд расположен в `frontend/` (React + TypeScript + Vite) и собирается в `app/static/spa/`. В Docker сборка выполняется автоматически в multi-stage `Dockerfile`.

Проверки: `ruff check .`, `pytest`, `cd frontend && npm run build`.

## Что умеет система

- Клиенты, контакты, воронка. Сделки из amoCRM и Radist сами не создаются: входящие
  пишутся в переписку, оператор связывает их со сделкой.
- Калькулятор КП по правилам `kp/README.md` рабочего движка: наценка железа ×1,45,
  НДС 22%, срок 14 дней, оплата 80% / 20% в течение 5 рабочих дней после УПД,
  оговорка курса ЦБ больше 3%, имя файла `Medialive КП <Ш×В> P<шаг> <тип>.pdf` без даты.
- Сумма сделки равна сумме КП без НДС. Закупка, профит, маржа и наценка видны только внутри сделки.
- PDF КП, DOCX/PDF бланки (договоры, спецификации, счета 80/20, акт, УПД, подряд, паспорт).
  Шаблоны загружаются в «Шаблоны». Реквизиты ООО «МЕДИАЛАЙВ» и ИП правятся в настройках юрлиц.
- Отправка текста и PDF одним сообщением в Radist. Имя файла уходит сырым UTF-8.
  Повторная отправка и время после 20:00 МСК требуют подтверждения.
- «Спросить Босса» и REST ассистента.
- Склад, монтажи, проекты, задачи, финансы проекта.

Правила читаются из `app/kp/data/hw_rules.json`. Активные цены — файл каталога,
который читает калькулятор (в Docker это том `catalog_data`, путь
`CATALOG_PATH`). Пока файл не загружен, берётся `app/kp/ref/catalog.json`.
Считает тот же `hw_calc.py`, PDF собирается из исходных `kp.html.j2` и `kp.css`.
Монтаж или шеф-монтаж выбирается в сделке. Администратор в разделе «Прайс»
загружает xlsx p10: шапка в строке 3, колонки № / Товары (работы, услуги) /
Кол-во / Ед / Цена, $ (USD). Загрузка заменяет активный прайс и оставляет
предыдущий в истории. Ручка: `POST /api/v1/kp/catalog/import`.

## Переменные окружения

Секреты только из env, в код не записываются.

| Переменная | Назначение |
|---|---|
| `SECRET_KEY` | Подпись JWT, в проде не короче 32 символов и не значение по умолчанию |
| `DATABASE_URL` | `postgresql+asyncpg://...` |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | База в Docker |
| `REDIS_URL` | Очередь воркера |
| `BIND_ADDRESS`, `APP_PORT` | Прод: `127.0.0.1` и `8010` |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ADMIN_FULL_NAME` | Первый администратор для `python -m app.seed` |
| `SEED_DEMO` | `1` — выдуманный контрагент, не реальные клиенты |
| `RADIST_API_KEY` | Заголовок `X-Api-Key` |
| `RADIST_COMPANY_ID` | `207300` |
| `RADIST_WEBHOOK_SECRET` | Секрет входящего вебхука `/api/v1/webhooks/radist/{secret}` |
| `RADIST_CONNECTION_MAX` | `90867` |
| `RADIST_CONNECTION_TELEGRAM` | `90868` |
| `XAI_API_KEY`, `XAI_BASE_URL`, `XAI_MODEL` | Сопроводительный текст КП. База `https://api.x.ai/v1` |
| `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | Разбор входящих, если ключ задан |
| `DADATA_API_KEY` | Подстановка реквизитов по ИНН. Без ключа ручка отвечает 422 |
| `BOSS_WEBHOOK_URL`, `BOSS_WEBHOOK_SECRET` | Исходящий вопрос. Заголовки `X-Boss-Signature`, `X-Hub-Signature-256: sha256=<hex>` и `Authorization: Bearer` |
| `BOSS_WEBHOOK_PROXY` | Необязательный HTTPS-прокси только для этого запроса |
| `ASSISTANT_API_TOKEN` | Входящие ответы и REST ассистента |
| `ASSISTANT_FEED_KEY` | Ключ `GET /api/assistant/pending?key=`. Пустое значение отключает ручку (404) |
| `TELEGRAM_WEBHOOK_SECRET`, `MAX_WEBHOOK_SECRET` | Старые вебхуки мессенджеров |
| `YANDEX_IMAP_USER`, `YANDEX_APP_PASSWORD` | Почта |
| `VK_GROUP_TOKEN`, `VK_CONFIRMATION_CODE`, `VK_SECRET` | ВКонтакте |
| `DOCUMENT_STORAGE_DIR` | Файлы документов |

`CERTBOT_EMAIL` нужен только скрипту деплоя, в приложение не попадает.

## API ассистента

Заголовок: `Authorization: Bearer $ASSISTANT_API_TOKEN`.

- `GET /api/assistant/deals`
- `GET /api/assistant/deals/{id}` — сделка и версии КП, включая внутреннюю экономику
- `PATCH /api/assistant/deals/{id}` — `title`, `status`, `amount`
- `POST /api/assistant/deals/{id}/calculations` — тело как у `POST /api/v1/leads/{id}/kp`
- `POST /api/assistant/messages` — `{ "deal_id", "text", "reply_to?" }`. `reply_to` закрывает один вопрос, без него закрываются все открытые вопросы сделки.
- `GET /api/assistant/pending?key=$ASSISTANT_FEED_KEY` — до 20 неотвеченных вопросов, сначала новые. Заголовки не нужны.

Исходящий вебхук Босса: JSON `{text, deal_id, summary}`. Подпись — hex HMAC-SHA256 сырого тела
в `X-Boss-Signature` и `X-Hub-Signature-256: sha256=<hex>`, плюс `Authorization: Bearer`.
Если push не дошёл, вопрос остаётся `pending`. Поллер забирает его через `GET /pending`.

Расчёт и КП для сотрудника: `POST /api/v1/leads/{id}/kp`, PDF `GET /api/v1/kp/{id}.pdf`,
превью текста `GET /api/v1/leads/{id}/kp/message`, отправка
`POST /api/v1/leads/{id}/kp/send`.

## Деплой на Ubuntu VPS

Рядом может жить сайт в `/var/www/medialive`. Скрипт его не трогает и пишет только
виртуальный хост `crm.medialive.ru`.

```bash
git clone https://github.com/vecherb-spec/newcrm.git /opt/ledops-src
cd /opt/ledops-src
git checkout main
sudo SECRET_KEY='случайная-строка-не-короче-32' \
  POSTGRES_PASSWORD='случайный-пароль-базы' \
  ADMIN_EMAIL='admin@medialive.ru' \
  ADMIN_PASSWORD='не-короче-12-символов' \
  ADMIN_FULL_NAME='Администратор' \
  CERTBOT_EMAIL='admin@medialive.ru' \
  bash deploy/deploy.sh
```

Повторный запуск не перезаписывает `/opt/ledops/.env` и не сбрасывает базу.
Сервис systemd: `ledops.service` (docker compose). API слушает только `127.0.0.1:8010`.
Nginx проксирует `crm.medialive.ru`, сертификат — certbot webroot в `/var/www/certbot`.

Проверка: `curl -fsS http://127.0.0.1:8010/health`.

Бэкап Postgres: `deploy/backup.sh`.

## Что осталось

- Редкие исключения (разовая наценка, NV7516, смешанные кабинеты) по-прежнему задаются вручную.
- Страницы «Наши работы» собраны из имеющихся фото: исходного `works_presets.json` в архиве не было.
- Живая выписка банка и 1С.
- Двусторонняя синхронизация amoCRM. Импорт не создаёт сделку без явного запуска импорта.
- LLM-текст КП включается только когда задан `XAI_API_KEY`; без ключа работает шаблон.
