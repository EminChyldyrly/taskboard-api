"""Check the complete report flow against a disposable local deployment."""
import json
import secrets
import time
from urllib.request import Request, urlopen

BASE_URL = "http://127.0.0.1:8000"


def request(path, *, token=None, payload=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = None if payload is None else json.dumps(payload).encode()
    with urlopen(Request(BASE_URL + path, data=body, headers=headers), timeout=5) as response:
        return json.load(response)


def main():
    credentials = {
        "email": f"{secrets.token_hex(8)}@example.test",
        "password": secrets.token_urlsafe(24),
    }
    request("/auth/register", payload=credentials)
    token = request("/auth/login", payload=credentials)["access_token"]
    request("/tasks", token=token, payload={"title": "Integration check"})
    report = request("/reports/task-summary", token=token, payload={})
    for _ in range(40):
        result = request(f"/reports/task-summary/{report['job_id']}", token=token)
        if result["state"] == "ready":
            if result["summary"] != {"todo": 1, "in_progress": 0, "done": 0}:
                raise RuntimeError(f"Unexpected summary: {result['summary']}")
            print("Celery report roundtrip passed")
            return
        if result["state"] == "failed":
            break
        time.sleep(0.5)
    raise RuntimeError(f"The worker did not produce a successful report: {result['state']}")


if __name__ == "__main__":
    main()
