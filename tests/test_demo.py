def test_demo_is_same_origin_browser_client(client):
    response = client.get("/demo")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["cache-control"] == "no-store"
    assert 'POST","/auth/register' in response.text
    assert 'GET","/tasks/summary' in response.text
    assert "localStorage" not in response.text
