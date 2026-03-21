"""API 엔드포인트 테스트."""

from fastapi.testclient import TestClient

from src.api.main import app

client = TestClient(app)


class TestHealthEndpoint:
    def test_health(self):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


class TestGraphEndpoints:
    def test_ontology_endpoint_exists(self):
        """온톨로지 엔드포인트가 존재하는지 확인 (인증 없이 422 반환)."""
        resp = client.post("/api/graph/ontology", json={})
        assert resp.status_code == 422  # validation error (missing fields)

    def test_build_endpoint_exists(self):
        resp = client.post("/api/graph/build", json={})
        assert resp.status_code == 422


class TestSimulationEndpoints:
    def test_create_endpoint_exists(self):
        resp = client.post("/api/simulation/create", json={})
        assert resp.status_code == 422

    def test_get_nonexistent_simulation(self):
        resp = client.get("/api/simulation/nonexistent")
        assert resp.status_code == 404


class TestReactEndpoints:
    def test_analyze_endpoint_exists(self):
        resp = client.post("/api/react/analyze", json={})
        assert resp.status_code == 422

    def test_chat_endpoint_exists(self):
        resp = client.post("/api/react/chat", json={})
        assert resp.status_code == 422
