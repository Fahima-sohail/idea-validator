from fastapi.testclient import TestClient

from services.ui.app import app


def test_ui_homepage_and_javascript_are_served():
    client = TestClient(app)

    homepage = client.get("/")
    javascript = client.get("/app.js")

    assert homepage.status_code == 200
    assert "Idea Validator" in homepage.text
    assert javascript.status_code == 200
    assert "Find ideas" in homepage.text


def test_ui_runtime_api_origin_is_read_when_requested(monkeypatch):
    monkeypatch.setenv("PUBLIC_API_BASE_URL", "http://api.example.test/")

    response = TestClient(app).get("/runtime-config.json")

    assert response.status_code == 200
    assert response.json() == {"apiBaseUrl": "http://api.example.test"}
