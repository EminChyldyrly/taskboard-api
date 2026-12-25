# Taskboard API — operational case study

**Goal:** make the existing backend verifiable end-to-end, rather than present a screenshots-only portfolio.

## Launch the actual demo

On a disposable Docker host, from the repository root:

```bash
docker compose --profile monitoring up --build -d
curl -f http://127.0.0.1:8000/ready
```

Open [the live task sandbox](http://localhost:8000/demo) and choose **Start isolated session**. It registers a generated `@example.test` account, logs in, renders actual REST responses and lets the visitor create, advance, reopen and delete tasks, read status counts, and submit/poll a Celery report. No mock service or personal e-mail is used, and JWTs remain in page memory. [Swagger UI](http://localhost:8000/docs) exposes the full API including assignments and comments.

Monitoring: [Prometheus](http://localhost:9090), [Grafana](http://localhost:3000), the API's [metrics](http://localhost:8000/metrics). The default Compose credentials and exposed endpoints are for an isolated local demo. Never expose metrics, Grafana, Redis or PostgreSQL as public admin surfaces.

## Verify the workload

Run against **only a disposable local stack** with no unrelated traffic:

```bash
python scripts/production_smoke.py --environment postgres-redis-compose --requests 200 --workers 8
python scripts/report_smoke.py
```

The benchmark uses a real HTTP server, three distinct generated accounts, twelve synthetic tasks, assignments, author/assignee and outsider access, comment round-trip, deletion, and three authenticated concurrent read paths (paginated list, individual task, summary). It checks expected 403/404 responses, HTTP 200 responses and exact equality between read count and Prometheus request-counter delta. Warm-up, account registration and serial writes are excluded from concurrent read latency. It records p50/p95/p99/max, elapsed time, throughput, status counts and cross-checks in JSON. Task rows are cleaned up; synthetic account rows remain, so destroy the disposable database afterward if it is safe to do so.

The Compose job in [CI](../.github/workflows/ci.yml) runs PostgreSQL, Redis, Celery, Prometheus and Grafana, executes the benchmark, verifies the report roundtrip and Prometheus scrape, and uploads a 30-day `taskboard-compose-benchmark` artifact. CI results are evidence for the specific commit and runner; the public Actions tab shows pass/fail independently.

### Measured loopback run — 24 Dec 2026

[Raw measurement JSON](benchmark-local-2026-12-24.json).

| Metric | Measurement |
|---|---:|
| Backend | SQLite, single Uvicorn process |
| Authenticated concurrent reads | 200/200 HTTP 200 |
| Concurrency | 8 |
| p50 / p95 / p99 | 13.67 / 26.21 / 57.46 ms |
| Read throughput | 507.95 req/s |
| Serial write operations | 26 |
| Serial write p95 | 4.86 ms |
| Prometheus counter delta | 200 (exact match) |
| Unit suite | 30 passed, 3 skipped (PostgreSQL/Redis-dependent), 90% line coverage |
| Alembic migration + schema check | passed |

These values came from one isolated Linux cloud-computer run, Python 3.12.16; they include local HTTP and application processing, **not Internet latency**, and are not an SLA or capacity guarantee. Docker, PostgreSQL and Redis binaries were unavailable on that machine. The local run did not exercise a live broker, PostgreSQL concurrency, or Grafana; use the Compose CI artifact for those dependencies rather than extrapolating.

To reproduce the fallback without Docker, create an isolated venv and run:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL="sqlite:///./disposable-demo.db"
alembic upgrade head
alembic check
uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
# in another terminal:
python scripts/production_smoke.py --environment sqlite-local --requests 200 --workers 8
pytest -q --cov=app --cov-report=term
```

### Verified full Compose loopback — GitHub Actions, 24 Dec 2026

[Main CI run #23](https://github.com/EminChyldyrly/taskboard-api/actions/runs/51517148708), tested commit [c12a9e4](https://github.com/EminChyldyrly/taskboard-api/commit/c12a9e4c6f0e43aea761efcb6bfdf353d055e1a4), GitHub Actions Linux runner, Python 3.14.4. The PostgreSQL/Redis/Celery/monitoring Compose stack passed its smoke checks. This is a separate synthetic loopback measurement, not a deployed service, a production load test or an SLA.

| Metric | Measurement |
|---|---:|
| Authenticated concurrent reads | 200/200 HTTP 200 |
| Concurrency | 8 |
| p50 / p95 / p99 | 20.79 / 29.39 / 38.96 ms |
| Read throughput | 367.05 req/s |
| Serial write operations | 26 |
| Serial write p95 | 6.68 ms |
| Prometheus counter delta | 200 (exact match) |

Original [benchmark archive](https://github.com/EminChyldyrly/taskboard-api/actions/runs/51517148708/artifacts/17739292924) (663 bytes, expires 23 Jan 2027); verified SHA-256 `403832973e0b36a295086cf03e01f467840d1def55deedb7ee9252f2ee65817e`. The unmodified JSON payload is preserved here for review after expiry:

```json
{
  "timestamp_utc": "2026-12-24T05:23:49.032318+00:00",
  "environment": "postgres-redis-compose",
  "python": "3.14.4",
  "workers": 8,
  "read_requests": {
    "count": 200,
    "p50_ms": 20.79,
    "p95_ms": 29.39,
    "p99_ms": 38.96,
    "max_ms": 46.29
  },
  "read_elapsed_seconds": 0.545,
  "read_requests_per_second": 367.05,
  "read_statuses": {
    "200": 200
  },
  "serial_write_requests": {
    "count": 26,
    "p50_ms": 4.03,
    "p95_ms": 6.68,
    "p99_ms": 6.75,
    "max_ms": 6.75
  },
  "setup_and_cleanup_statuses": {
    "GET 200": 2,
    "POST 201": 16,
    "POST 200": 3,
    "GET 404": 2,
    "PATCH 403": 1,
    "PATCH 200": 1,
    "DELETE 204": 12
  },
  "metrics_counter_delta": 200,
  "checks": [
    "readiness",
    "JWT login",
    "author/assignee and outsider access",
    "comments",
    "list pagination",
    "task summary",
    "cleanup",
    "Prometheus request counter"
  ],
  "note": "Loopback synthetic benchmark, not a production capacity estimate. Disposable accounts remain in the database."
}
```

## Observe failures and bottlenecks

The Grafana dashboard tracks request rate and p95. Inspect `taskboard_requests_total` by route/status and `taskboard_request_duration_seconds_bucket` for latency distributions. Compare wall-clock script latency with server-side metrics rather than assuming they are equivalent.

- Liveness `/health`; database readiness `/ready` returns 503 when DB access fails.
- Failed authorization appears as 403/404, not 500; unexpected 5xx need investigation from structured logs. The benchmark fails immediately if a response differs from the expected status or payload.
- Login rate limit depends on Redis; rate-limit storage failure returns 503. Summary falls back to DB when cache is unavailable. Celery report submission without Redis returns 503.
- In the full Compose stack, after completing a disposable run, test controlled outage scenarios and rerun the script only after recovery. Keep logs free of credentials/payloads.

## Public hosting boundary

A persistent Internet-accessible instance is **not confirmed deployed** here. This repository provides a real demo served by the app and a verified local run. A public deployment needs an authorized hosting account and reverse proxy/TLS, a non-default generated shared secret, PostgreSQL and Redis credentials, a worker service, private metrics access, resource/rate limits to prevent public-demo abuse, backup/retention policy, and a health check. Restrict demo data to synthetic records. Do not promise durability for a free host with ephemeral storage or expiring databases. Free plans may also suspend, impose quotas, or exclude workers. No paid service or account was created for this case.

Production startup (`APP_ENV=production`) rejects a missing, empty or whitespace-only `REDIS_URL`. Redis unavailability during authentication returns HTTP 503 rather than silently bypassing the rate limit. `/ready` checks the database, not the broker or worker; verify those separately. Route public traffic exclusively through a TLS reverse proxy, disallow `/metrics` on the public proxy, and let Prometheus scrape the API on a private network. Do not publish the API container port directly. This is a deployment prerequisite, not a deployed proxy configuration.

Use the actual public URL only after a successful independent HTTP check and after reviewing costs and data access.
