from tests.conftest import make_user


def test_summary_counts_only_participant_tasks(client):
    assignee, headers = make_user(client, "assignee@example.com")
    _, owner = make_user(client, "owner@example.com")
    client.post("/tasks", headers=owner, json={"title": "Shared", "assignee_id": assignee}).raise_for_status()
    client.post("/tasks", headers=owner, json={"title": "Private"}).raise_for_status()
    assert client.get("/tasks/summary", headers=headers).json() == {"todo": 1, "in_progress": 0, "done": 0}
    assert client.get("/tasks/summary", headers=owner).json()["todo"] == 2


def test_metrics_use_route_templates(client):
    client.get("/tasks/12345678")
    metrics = client.get("/metrics")
    assert 'route="/tasks/{task_id}"' in metrics.text
    assert "12345678" not in metrics.text
