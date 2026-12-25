import pytest

from app.config import Settings


@pytest.mark.parametrize("redis_url", [None, "", "   "])
def test_production_requires_configured_redis(monkeypatch, redis_url):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "a" * 48)
    if redis_url is None:
        monkeypatch.delenv("REDIS_URL", raising=False)
    else:
        monkeypatch.setenv("REDIS_URL", redis_url)
    with pytest.raises(ValueError, match="REDIS_URL must be set in production"):
        Settings()


def test_production_accepts_redis_url(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "a" * 48)
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")
    assert Settings().redis_url == "redis://redis:6379/0"


def test_development_can_run_without_redis(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("REDIS_URL", raising=False)
    assert Settings().redis_url is None
