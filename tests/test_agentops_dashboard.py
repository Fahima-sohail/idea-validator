from fastapi.testclient import TestClient

from services.agentops.app import app


def test_agentops_dashboard_route_is_available_without_database():
    response = TestClient(app).get("/dashboard")

    assert response.status_code == 200
    assert "AgenticOps dashboard" in response.text
    assert "/evaluation" in response.text
    assert "/metrics" in response.text
    assert "/runs/" in response.text
    assert "Retrieval baseline" in response.text
    assert "retrieval-metrics" in response.text
    assert "Drift status" in response.text
    assert 'id="drift-status" class="muted"' in response.text
    assert 'id="evaluation-status" class="muted"' in response.text
    assert "STUB: evaluation and drift reports" not in response.text


def test_evaluation_route_reads_report_from_configured_path(tmp_path, monkeypatch):
    report_path = tmp_path / "report.json"
    report_path.write_text('{"evaluation_status":"PROVISIONAL","metrics":{"examples":36}}', encoding="utf-8")
    monkeypatch.setenv("AGENTOPS_EVALUATION_REPORT_PATH", str(report_path))

    response = TestClient(app).get("/evaluation")

    assert response.status_code == 200
    assert response.json() == {"evaluation_status": "PROVISIONAL", "metrics": {"examples": 36}}


def test_evaluation_route_explains_missing_report_without_zero_metrics(monkeypatch):
    monkeypatch.delenv("AGENTOPS_EVALUATION_REPORT_PATH", raising=False)

    response = TestClient(app).get("/evaluation")

    assert response.status_code == 200
    assert response.json()["evaluation_status"] == "PENDING"
    assert "zero performance" in response.json()["detail"]
