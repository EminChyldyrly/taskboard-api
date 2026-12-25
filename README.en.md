# taskboard-api

A task-tracker REST API built with **FastAPI + PostgreSQL**: JWT authentication, author/assignee roles, filtering and pagination, comments, Alembic migrations, one-command startup with Docker Compose.

## Quick start

```bash
docker compose up --build
```

The API is served at http://localhost:8000, the interactive OpenAPI docs at http://localhost:8000/docs, and a live same-origin task sandbox at http://localhost:8000/demo. Migrations are applied automatically on container start. The sandbox creates a synthetic account on the actual API and never stores its JWT in local storage.

## Endpoints

| Method | Path | Description |
|---|---|---|
| POST | `/auth/register` | sign up (e-mail, password of 8+ characters) |
| POST | `/auth/login` | log in, returns a JWT |
| POST | `/tasks` | create a task, optionally with an assignee |
| GET | `/tasks` | tasks where you are the author or the assignee; filters `status`, `assignee_id`, search `q`, pagination `limit` (1–100) and `offset` |
| GET | `/tasks/{id}` | a single task |
| PATCH | `/tasks/{id}` | the author edits any field, the assignee only `status` |
| DELETE | `/tasks/{id}` | author only |
| POST, GET | `/tasks/{id}/comments` | comments, visible to the author and the assignee |
| GET | `/health` | process liveness |
| GET | `/ready` | database connectivity, HTTP 503 on failure |

Tasks of other users answer `404` so their existence is not revealed.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

Tests run against in-memory SQLite with a fresh database per test, so PostgreSQL is not required. CI runs them on every push.

## License

MIT

Set `APP_ENV=production` and a shared random `SECRET_KEY` of at least 32 bytes for production, together with a non-empty `REDIS_URL` for shared authentication rate limits. Authentication returns HTTP 503 when Redis is unreachable. In development, omitting the key generates one per process and invalidates tokens after a restart. Generate a key with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. The PostgreSQL credentials in Compose are for local use.

## Authentication and operations

Existing PBKDF2 password hashes are upgraded to Argon2id after successful login. Sign in again after upgrading because older tokens lack the newly required issuer, audience, and issue-time claims. With Redis configured, authentication is limited per client IP and endpoint. Set `AUTH_REQUESTS_PER_MINUTE` to tune the default of 20. Trust forwarded IP headers only from the actual reverse proxy. If Redis is unavailable, authentication and report submission return HTTP 503.

`GET /tasks/summary` returns status counts for the signed-in participant. Redis caches the counts for 15 seconds and the endpoint queries the database if the cache is unavailable. After assignment or status changes, counts may lag until the TTL expires.

Submit a fresh background report with `POST /reports/task-summary` and poll `GET /reports/task-summary/{job_id}` with the same account. A Celery worker computes the counts. Redis keeps completed results for five minutes. An expired result and a job that has yet to finish both return `pending_or_expired`. Poll at a bounded interval and stop after five minutes.

JSON access events contain the route template, method, status and duration. Run `docker compose --profile monitoring up --build` for Prometheus at http://localhost:9090 and Grafana at http://localhost:3000. Keep Redis and the API’s `/metrics` endpoint behind the private network boundary in a public deployment. The included monitoring setup assumes a single API worker.

`python scripts/load_smoke.py` sends 100 concurrent readiness requests in batches of up to eight to the local API. Its p95 is a local smoke result.

```mermaid
flowchart TD
    Client --> API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> Redis[(Redis)]
    Redis --> Worker[Celery worker]
    Worker --> DB
    Worker --> Redis
    Prometheus -->|Scrapes metrics| API
    Grafana --> Prometheus
```

When the checks pass on `main`, GitHub Actions uploads a Docker image archive for that commit with a SHA-256 checksum. The archive is available in the workflow run for seven days. Verify it with `sha256sum -c taskboard-api.tar.gz.sha256` and load it with `docker load -i taskboard-api.tar.gz`.


## Reproducible production-style case

See [operational runbook and measured benchmark](docs/production-case.md) for a disposable full-stack launch, live browser demo, authenticated workload, monitoring and public-hosting limitations. The checked-in sample is a local SQLite result, not a PostgreSQL or production capacity claim. The Compose CI job generates its own PostgreSQL/Redis benchmark JSON on each run.
