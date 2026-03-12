"""Tests for Model Metrics and Data Quality Reports API endpoints.

These tests verify that the API endpoints are properly registered.
The service layer logic is tested separately in test_storage_and_metrics.py.
"""

from __future__ import annotations

import httpx
import pytest

from app.main import app


def test_model_metrics_endpoints_in_openapi() -> None:
    """Verify model metrics endpoints are registered in OpenAPI schema."""
    openapi = app.openapi()
    paths = openapi.get("paths", {})
    
    # List metrics
    assert "/api/v1/model-versions/{version_id}/metrics" in paths
    assert "get" in paths["/api/v1/model-versions/{version_id}/metrics"]
    
    # Create metric
    assert "post" in paths["/api/v1/model-versions/{version_id}/metrics"]
    
    # Bulk create metrics
    assert "/api/v1/model-versions/{version_id}/metrics/bulk" in paths
    assert "post" in paths["/api/v1/model-versions/{version_id}/metrics/bulk"]


def test_quality_reports_endpoints_in_openapi() -> None:
    """Verify quality reports endpoints are registered in OpenAPI schema."""
    openapi = app.openapi()
    paths = openapi.get("paths", {})
    
    # List quality reports
    assert "/api/v1/dataset-versions/{version_id}/quality-reports" in paths
    assert "get" in paths["/api/v1/dataset-versions/{version_id}/quality-reports"]
    
    # Create quality report
    assert "post" in paths["/api/v1/dataset-versions/{version_id}/quality-reports"]
    
    # Legacy quality report endpoint should still exist
    assert "/api/v1/dataset-versions/{version_id}/quality-report" in paths
    assert "get" in paths["/api/v1/dataset-versions/{version_id}/quality-report"]


@pytest.mark.anyio
async def test_model_metrics_endpoint_requires_auth(client: httpx.AsyncClient) -> None:
    """Test that model metrics endpoint requires authentication (proves it exists)."""
    # Without auth, should get 401/403, not 404
    response = await client.get("/api/v1/model-versions/1/metrics")
    assert response.status_code in (401, 403), f"Expected 401/403, got {response.status_code}"


@pytest.mark.anyio
async def test_quality_reports_endpoint_requires_auth(client: httpx.AsyncClient) -> None:
    """Test that quality reports endpoint requires authentication (proves it exists)."""
    # Without auth, should get 401/403, not 404
    response = await client.get("/api/v1/dataset-versions/1/quality-reports")
    assert response.status_code in (401, 403), f"Expected 401/403, got {response.status_code}"
