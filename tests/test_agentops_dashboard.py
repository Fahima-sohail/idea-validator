from fastapi.testclient import TestClient

from services.agentops.app import app


def test_agentops_dashboard_route_is_available_without_database():
    response = TestClient(app).get("/dashboard")

    assert response.status_code == 200
    assert "AgenticOps dashboard" in response.text
    assert "/metrics" in response.text
    assert "/runs/" in response.text
    assert "STUB: evaluation and drift reports" in response.text
