"""Bounded end-to-end benchmark for a disposable LOCAL Taskboard instance."""
import argparse
import json
import platform
import secrets
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def percentile(values, p):
    return sorted(values)[ceil(p * len(values)) - 1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--requests", type=int, default=200)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--environment", required=True, choices=["sqlite-local", "postgres-redis-compose"])
    parser.add_argument("--output", type=Path, default=Path("benchmark.json"))
    args = parser.parse_args()
    if not 1 <= args.workers <= 16 or not 1 <= args.requests <= 1000:
        parser.error("Use 1–16 workers and 1–1000 requests against a disposable local instance.")
    if not 1 <= args.port <= 65535:
        parser.error("Invalid port")
    base = f"http://127.0.0.1:{args.port}"
    counts = Counter()

    def request(method, path, *, token=None, data=None, expected=200):
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        body = None
        if data is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data).encode()
        start = perf_counter()
        try:
            with urlopen(Request(base + path, data=body, headers=headers, method=method), timeout=10) as response:
                status, content = response.status, response.read()
        except HTTPError as exc:
            status, content = exc.code, exc.read()
        elapsed = (perf_counter() - start) * 1000
        if status != expected:
            raise RuntimeError(f"{method} {path.split('?')[0]} returned {status}, expected {expected}")
        return status, content, elapsed

    def call(method, path, **kwargs):
        status, content, elapsed = request(method, path, **kwargs)
        counts[f"{method} {status}"] += 1
        return json.loads(content) if content else None, elapsed

    def account():
        data = {"email": f"benchmark-{secrets.token_hex(8)}@example.test", "password": secrets.token_urlsafe(24)}
        user, _ = call("POST", "/auth/register", data=data, expected=201)
        session, _ = call("POST", "/auth/login", data=data)
        return user["id"], session["access_token"]

    call("GET", "/ready")
    _, owner = account()
    assignee_id, assignee = account()
    _, outsider = account()
    ids = []
    writes = []
    for i in range(12):
        task, duration = call("POST", "/tasks", token=owner,
                              data={"title": f"Benchmark task {i}", "assignee_id": assignee_id},
                              expected=201)
        ids.append(task["id"])
        writes.append(duration)

    path = f"/tasks/{ids[0]}"
    call("GET", path, token=outsider, expected=404)
    call("PATCH", path, token=assignee, data={"title": "not permitted"}, expected=403)
    result, duration = call("PATCH", path, token=assignee, data={"status": "in_progress"})
    writes.append(duration)
    assert result["status"] == "in_progress"
    _, duration = call("POST", path + "/comments", token=owner, data={"text": "Synthetic benchmark comment"}, expected=201)
    writes.append(duration)
    comments, _ = call("GET", path + "/comments", token=assignee)
    assert len(comments) == 1

    def reads(i):
        endpoint = ["/tasks?limit=5&offset=0", f"/tasks/{ids[i % len(ids)]}", "/tasks/summary"][i % 3]
        status, content, latency = request("GET", endpoint, token=assignee)
        value = json.loads(content)
        if i % 3 == 0:
            assert value["total"] == 12 and len(value["items"]) == 5
        elif i % 3 == 1:
            assert value["id"] == ids[i % len(ids)]
        else:
            assert sum(value.values()) == 12
        return status, latency

    # Warm the three request paths; exclude warm-up and setup from read latency.
    for i in range(3):
        reads(i)
    _, metrics_before, _ = request("GET", "/metrics")
    start = perf_counter()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(reads, range(args.requests)))
    seconds = perf_counter() - start
    _, metrics_after, _ = request("GET", "/metrics")
    latencies = [latency for _, latency in results]

    def counters(exposition):
        total = 0.0
        for line in exposition.decode().splitlines():
            if line.startswith("taskboard_requests_total{") and 'method="GET"' in line and ('route="/tasks"' in line or 'route="/tasks/{task_id}"' in line or 'route="/tasks/summary"' in line) and 'status="200"' in line:
                total += float(line.split()[-1])
        return total

    increase = counters(metrics_after) - counters(metrics_before)
    assert increase == args.requests, f"Metrics count mismatch: {increase} versus {args.requests}; use an isolated instance"
    for task_id in ids:
        _, duration = call("DELETE", f"/tasks/{task_id}", token=owner, expected=204)
        writes.append(duration)
    call("GET", path, token=owner, expected=404)

    def stats(values):
        return {"count": len(values), "p50_ms": round(median(values), 2),
                "p95_ms": round(percentile(values, .95), 2),
                "p99_ms": round(percentile(values, .99), 2), "max_ms": round(max(values), 2)}

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "environment": args.environment, "python": platform.python_version(),
        "workers": args.workers, "read_requests": stats(latencies),
        "read_elapsed_seconds": round(seconds, 3), "read_requests_per_second": round(args.requests / seconds, 2),
        "read_statuses": dict(Counter(str(status) for status, _ in results)),
        "serial_write_requests": stats(writes), "setup_and_cleanup_statuses": dict(counts),
        "metrics_counter_delta": int(increase), "checks": ["readiness", "JWT login", "author/assignee and outsider access",
                  "comments", "list pagination", "task summary", "cleanup", "Prometheus request counter"],
        "note": "Loopback synthetic benchmark, not a production capacity estimate. Disposable accounts remain in the database."
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
