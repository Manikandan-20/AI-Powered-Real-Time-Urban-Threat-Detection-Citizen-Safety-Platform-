"""Tests for root, health check, and Swagger documentation endpoints."""


def test_root_endpoint(client):
    resp = client.get("/")
    assert resp.status_code == 200
    data = resp.json()
    assert data["docs_url"] == "/docs"
    assert data["health_url"] == "/health"
    assert "prototype_notice" in data


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
    assert "ai_models" in data
    assert "person_detection" in data["ai_models"]
    assert "violence_detection" in data["ai_models"]
    assert "fire_smoke_detection" in data["ai_models"]


def test_swagger_docs_available(client):
    resp = client.get("/docs")
    assert resp.status_code == 200
    assert "Swagger UI" in resp.text
