# taskboard-api

[![tests](https://github.com/EminChyldyrly/taskboard-api/actions/workflows/ci.yml/badge.svg)](https://github.com/EminChyldyrly/taskboard-api/actions/workflows/ci.yml)

REST API трекера задач на **FastAPI + PostgreSQL**: регистрация и вход по JWT, роли «автор» и «исполнитель», фильтры и пагинация, комментарии, миграции Alembic, запуск одной командой через Docker Compose.

*English: [README.en.md](README.en.md)*

## Быстрый старт

```bash
docker compose up --build
```

Сервис поднимется на http://localhost:8000, интерактивная документация — http://localhost:8000/docs. Миграции применяются автоматически при старте контейнера.

Пример работы:

```bash
# регистрация и вход
curl -X POST localhost:8000/auth/register -H 'Content-Type: application/json' \
     -d '{"email":"anna@example.com","password":"password123"}'
TOKEN=$(curl -s -X POST localhost:8000/auth/login -H 'Content-Type: application/json' \
     -d '{"email":"anna@example.com","password":"password123"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

# создать задачу и посмотреть список
curl -X POST localhost:8000/tasks -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
     -d '{"title":"Подготовить релиз"}'
curl "localhost:8000/tasks?status=todo&limit=10" -H "Authorization: Bearer $TOKEN"
```

## Эндпоинты

| Метод | Путь | Что делает |
|---|---|---|
| POST | `/auth/register` | регистрация (e-mail, пароль от 8 символов) |
| POST | `/auth/login` | вход, возвращает JWT |
| POST | `/tasks` | создать задачу (автор — текущий пользователь), можно сразу назначить исполнителя |
| GET | `/tasks` | задачи, где вы автор или исполнитель; фильтры `status`, `assignee_id`, поиск `q`, пагинация `limit` (1–100) и `offset` |
| GET | `/tasks/{id}` | одна задача |
| PATCH | `/tasks/{id}` | автор меняет любые поля, исполнитель — только `status` |
| DELETE | `/tasks/{id}` | удалить может только автор |
| POST, GET | `/tasks/{id}/comments` | комментарии доступны автору и исполнителю |
| GET | `/health` | проверка работы процесса |
| GET | `/ready` | проверка подключения к БД, HTTP 503 при ошибке |

Статусы задачи: `todo`, `in_progress`, `done`. Чужая задача отвечает `404`, чтобы не раскрывать её существование.

## Схема базы данных

```
users     (id, email UNIQUE, password_hash, created_at)
tasks     (id, title, description, status, author_id → users, assignee_id → users NULL, created_at, updated_at)
comments  (id, task_id → tasks, author_id → users, text, created_at)
```

Индексы: `users.email` (уникальный), `tasks.status`, `tasks.author_id`, `tasks.assignee_id`, `comments.task_id`.

## Запуск без Docker

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/taskboard   # по умолчанию SQLite-файл
alembic upgrade head
uvicorn app.main:app --reload
```

## Тесты

```bash
pip install -r requirements-dev.txt
pytest -q
```

Тесты используют SQLite в памяти и отдельную базу на каждый тест, поэтому PostgreSQL для них не нужен. Покрыты: регистрация и вход, права доступа (автор, исполнитель, посторонний), фильтры и пагинация, комментарии, валидация, хеширование паролей и токены. Тесты запускаются в GitHub Actions на каждый push.

## Настройки

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./taskboard.db` | строка подключения к базе |
| `APP_ENV` | `development` | для продакшена задайте `production` |
| `SECRET_KEY` | случайный ключ на процесс | в продакшене обязателен, минимум 32 байта |
| `REDIS_URL` | не задан | в продакшене обязателен для ограничений запросов авторизации; при сбое Redis авторизация возвращает 503 |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | срок жизни токена |

## Устройство проекта

```
app/            приложение: main.py, models.py, schemas.py, security.py, deps.py, routers/
migrations/     миграции Alembic
tests/          тесты pytest
```

Пароли хешируются PBKDF2-SHA256 (стандартная библиотека) с солью, токены подписываются HS256.

## Лицензия

MIT

В разработке без `SECRET_KEY` токены перестают действовать при перезапуске. Для нескольких процессов задайте общий ключ. Сгенерировать его можно командой `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Пароли PostgreSQL из Compose предназначены для локального запуска.

## Аутентификация и эксплуатация

Хеши PBKDF2 обновляются до Argon2id после успешного входа. После обновления приложения войди заново. Старые токены не содержат обязательных полей издателя, аудитории и времени выпуска. Redis ограничивает запросы отдельно для каждого IP и маршрута аутентификации. Значение по умолчанию 20 запросов в минуту, настройка `AUTH_REQUESTS_PER_MINUTE`. Доверяй заголовкам с IP только от своего обратного прокси. При отказе Redis аутентификация и отправка отчётов возвращают HTTP 503.

`GET /tasks/summary` считает задачи по статусам для текущего участника. Redis хранит сводку 15 секунд. При сбое кеша API читает данные из базы. После смены исполнителя или статуса данные в сводке могут отставать на время жизни кеша.

`POST /reports/task-summary` ставит в очередь Celery пересчёт сводки. `GET /reports/task-summary/{job_id}` возвращает статус и готовую сводку для аккаунта, который запустил отчёт. Результат хранится пять минут. Статус `pending_or_expired` означает, что результат пока отсутствует или уже истёк.

Логи запросов в JSON содержат шаблон маршрута, HTTP-метод, статус и длительность. Команда `docker compose --profile monitoring up --build` запускает Prometheus на http://localhost:9090 и Grafana на http://localhost:3000. При публичном развёртывании оставь Redis и `/metrics` в закрытой сети. Конфигурация мониторинга рассчитана на один процесс API.

`python scripts/load_smoke.py` проверяет локальный `/ready` на 100 запросах с параллелизмом до восьми и печатает p95. [Схема архитектуры](README.en.md#authentication-and-operations).

После успешных проверок в `main` GitHub Actions сохраняет архив Docker-образа для этого коммита и контрольную сумму SHA-256. Артефакт доступен в запуске CI семь дней. Проверь его командой `sha256sum -c taskboard-api.tar.gz.sha256` и загрузи через `docker load -i taskboard-api.tar.gz`.


## Демонстрация и замеры

Интерактивная страница [http://localhost:8000/demo](http://localhost:8000/demo) работает с настоящим API: создаёт синтетический аккаунт, задачи, меняет их статусы и запускает отчёт. Не требует личной почты, JWT хранится только до закрытия страницы. Используйте отдельную тестовую базу.

[Runbook и зафиксированный эксперимент](docs/production-case.md): запуск полного Compose-стека, авторизованная нагрузка, контроль доступа, сверка счётчиков Prometheus и ограничения хостинга. Локальный результат SQLite не характеризует производительность PostgreSQL и не является SLA. Compose CI отдельно формирует артефакт с метриками полного стека.
