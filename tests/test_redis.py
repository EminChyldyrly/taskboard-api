"""Opt-in integration tests against a disposable Redis instance."""
import os

import pytest
from redis import Redis

from app import rate_limit, task_summary
from app.routers import reports
from tests.conftest import make_user


@pytest.fixture
def redis_db(monkeypatch):
    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("TEST_REDIS_URL is required")
    redis = Redis.from_url(url)
    redis.ping()
    monkeypatch.setattr(rate_limit, "redis_client", redis)
    monkeypatch.setattr(task_summary, "redis_client", redis)
    try:
        yield redis
    finally:
        for key in redis.scan_iter("taskboard:*"):
            redis.delete(key)
        redis.close()


def test_redis_limits_login(client, redis_db, monkeypatch):
    monkeypatch.setattr(rate_limit, "settings", type("Settings", (), {"auth_requests_per_minute": 2})())
    payload = {"email": "no-account@example.com", "password": "wrong"}
    for _ in range(2):
        assert client.post("/auth/login", json=payload).status_code == 401
    response = client.post("/auth/login", json=payload)
    assert response.status_code == 429
    assert 0 < int(response.headers["Retry-After"]) <= 60


def test_summary_cache_is_scoped_and_expires(client, redis_db):
    author, auth = make_user(client, "author@example.com")
    _, other = make_user(client, "other@example.com")
    assert client.get("/tasks/summary", headers=auth).json()["todo"] == 0
    client.post("/tasks", headers=auth, json={"title": "New"}).raise_for_status()
    assert client.get("/tasks/summary", headers=auth).json()["todo"] == 0
    key = f"taskboard:summary:v1:{author}"
    assert 0 < redis_db.ttl(key) <= 15
    redis_db.delete(key)
    assert client.get("/tasks/summary", headers=auth).json()["todo"] == 1
    assert client.get("/tasks/summary", headers=other).json()["todo"] == 0


def test_report_owner_scope(client, monkeypatch):
    from types import SimpleNamespace

    from celery.result import EagerResult

    monkeypatch.setattr(reports, "settings", SimpleNamespace(redis_url="configured"))
    jobs = {}

    def publish(*, args, task_id, **kwargs):
        jobs[task_id] = EagerResult(task_id, {"todo": 2}, state="SUCCESS")

    def lookup(task_id):
        return jobs.get(task_id, EagerResult(task_id, None, state="PENDING"))

    monkeypatch.setattr(reports.generate_summary, "apply_async", publish)
    monkeypatch.setattr(reports.celery, "AsyncResult", lookup)
    _, owner = make_user(client, "owner@example.com")
    _, other = make_user(client, "other@example.com")
    response = client.post("/reports/task-summary", headers=owner)
    assert response.status_code == 202
    url = f"/reports/task-summary/{response.json()['job_id']}"
    assert client.get(url, headers=owner).json()["summary"]["todo"] == 2
    assert client.get(url, headers=other).json()["summary"] is None
