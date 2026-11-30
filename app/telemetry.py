"""Request metrics and JSON access logs without request data."""
import json
import logging
from time import perf_counter

from prometheus_client import Counter, Histogram

logger = logging.getLogger("uvicorn.error")
requests = Counter("taskboard_requests", "Completed HTTP requests", ["method", "route", "status"])
duration = Histogram("taskboard_request_duration_seconds", "HTTP request duration", ["method", "route"])


async def observe_request(request, call_next):
    start = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = getattr(request.scope.get("route"), "path", "unmatched")
        if route != "/metrics":
            method = request.method if request.method in {"GET", "POST", "PATCH", "DELETE", "HEAD", "OPTIONS"} else "OTHER"
            elapsed = perf_counter() - start
            requests.labels(method, route, status).inc()
            duration.labels(method, route).observe(elapsed)
            logger.info(json.dumps({
                "event": "http_request",
                "method": method,
                "route": route,
                "status": status,
                "duration_ms": round(elapsed * 1000, 2),
            }))
