"""Tests for the diagnostic ``/health`` endpoint and global JSON error handlers."""

from unittest.mock import patch


def test_health_returns_ok_with_all_tables_present(client):
    """GET /health should confirm DB connectivity and all 3 schema tables."""
    response = client.get("/health")
    data = response.get_json()

    assert response.status_code == 200
    assert data["status"] == "ok"
    assert data["database"]["connected"] is True
    assert data["database"]["missing_tables"] == []
    assert "storage" not in data


def test_health_with_storage_check_ok(client):
    """GET /health?check_storage=true reports ok when Supabase Storage works."""
    with patch(
        "routes.health.check_storage_bucket",
        return_value=(True, "Bucket 'sightings-photos' is reachable."),
    ):
        response = client.get("/health?check_storage=true")
        data = response.get_json()

    assert response.status_code == 200
    assert data["status"] == "ok"
    assert data["storage"]["connected"] is True


def test_health_with_storage_check_failure_marks_degraded(client):
    """A failing Storage check should mark overall health as degraded."""
    with patch(
        "routes.health.check_storage_bucket",
        return_value=(False, "Bucket not found"),
    ):
        response = client.get("/health?check_storage=true")
        data = response.get_json()

    assert response.status_code == 200
    assert data["status"] == "degraded"
    assert data["storage"]["connected"] is False
    assert "Bucket not found" in data["storage"]["detail"]


def test_unknown_route_returns_json_404(client):
    """Global error handler should return JSON rather than an HTML 404 page."""
    response = client.get("/this-route-does-not-exist")
    data = response.get_json()

    assert response.status_code == 404
    assert response.content_type.startswith("application/json")
    assert "error" in data


def test_cors_header_is_present(client):
    """Responses must include CORS headers so the standalone JS frontend works."""
    response = client.get("/health")
    assert response.headers.get("Access-Control-Allow-Origin") == "*"
