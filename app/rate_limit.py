"""Shared authentication rate limits backed by Redis."""
import logging
from hashlib import sha256

from fastapi import HTTPException, Request
from redis import Redis
from redis.exceptions import RedisError

from app.config import settings

logger = logging.getLogger(__name__)
redis_client = Redis.from_url(settings.redis_url, socket_timeout=1, socket_connect_timeout=1) if settings.redis_url else None
_INCREMENT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return {count, redis.call('TTL', KEYS[1])}
"""


def limit_auth(request: Request) -> None:
    if redis_client is None:
        return
    endpoint = request.scope["route"].name
    address = request.client.host if request.client else "unknown"
    digest = sha256(address.encode()).hexdigest()
    try:
        count, ttl = redis_client.eval(_INCREMENT, 1, f"taskboard:auth:{endpoint}:{digest}", 60)
    except RedisError as exc:
        logger.warning("auth_rate_limit_unavailable")
        raise HTTPException(status_code=503, detail="Authentication temporarily unavailable") from exc
    if count > settings.auth_requests_per_minute:
        raise HTTPException(status_code=429, detail="Too many requests", headers={"Retry-After": str(max(ttl, 1))})
