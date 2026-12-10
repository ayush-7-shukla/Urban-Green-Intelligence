from fastapi.testclient import TestClient

from backend.app.main import app


DEMO = {
    "region": "clement_town",
    "model": "ridge_regression",
    "horizon_hours": 24,
    "target_acquisition_time_utc": "2026-05-17T05:17:34.218Z",
}


def test_frozen_thresholds_report_cutoff_and_unavailable_summer():
    with TestClient(app) as client:
        response = client.get("/api/v1/heat-risk/thresholds")
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["reference_cutoff_utc"] == "2026-01-22T05:18:33.033000+00:00"
        seasons = {row["season"]: row for row in data["seasons"]}
        assert seasons["DJF"]["p50_celsius"] == 18.851882953596935
        assert seasons["JJA"]["threshold_status"] == "insufficient_historical_support"
        assert seasons["JJA"]["p50_celsius"] is None


def test_heat_risk_availability_is_observed_and_filtered():
    with TestClient(app) as client:
        response = client.get("/api/v1/heat-risk/availability", params={"region": "Clement Town", "model": "ridge_regression", "horizon_hours": 24})
        assert response.status_code == 200
        rows = response.json()["data"]
        assert rows
        assert all(row["region_name"] == "Clement Town" and row["model_id"] == "ridge_regression" for row in rows)
        assert all(row["forecast_horizon_hours"] == 24 for row in rows)
        assert any(row["target_acquisition_time_utc"].startswith("2026-05-17") for row in rows)
        bad_model = client.get("/api/v1/heat-risk/availability", params={"model": "made_up_model"})
        assert bad_model.status_code == 404
        bad_horizon = client.get("/api/v1/heat-risk/availability", params={"horizon_hours": 25})
        assert bad_horizon.status_code == 400


def test_demo_map_reconciles_categories_and_uses_authoritative_geometry_ids():
    with TestClient(app) as client:
        map_response = client.get("/api/v1/heat-risk/map", params=DEMO)
        assert map_response.status_code == 200, map_response.text
        data = map_response.json()["data"]
        counts = data["counts"]
        assert counts["total_assigned_grid_cells"] == 400
        assert counts["available_predicted_cells"] == 400
        assert counts["low"] == 0
        assert counts["moderate"] == 391
        assert counts["high"] == 9
        assert counts["classified_cells"] == counts["low"] + counts["moderate"] + counts["high"]
        assert counts["classified_cells"] + counts["unclassified_cells"] == counts["total_assigned_grid_cells"]
        assert data["coverage"]["classification_coverage_pct"] == 100.0
        assert abs(sum(data["category_percentages_among_classified_cells"].values()) - 100.0) < 1e-8
        geometry = client.get("/api/v1/geometry/grids", params={"region": "clement_town"}).json()["features"]
        assert {f["properties"]["grid_id"] for f in geometry} == {cell["grid_id"] for cell in data["cells"]}
        assert data["actual_is_retrospective_evaluation_only"] is True


def test_grid_detail_returns_backend_category_thresholds_and_advanced_features():
    with TestClient(app) as client:
        mapped = client.get("/api/v1/heat-risk/map", params=DEMO).json()["data"]
        chosen = next(cell for cell in mapped["cells"] if cell["predicted_category"] != "no_data")
        detail = client.get(f"/api/v1/heat-risk/grid/{chosen['grid_id']}", params=DEMO)
        assert detail.status_code == 200, detail.text
        data = detail.json()["data"]
        assert data["predicted_category"] == chosen["predicted_category"]
        assert data["target_acquisition_time_utc"].startswith("2026-05-17T05:17:34.218")
        technical = data["technical_details"]
        assert technical["p50_celsius"] == chosen["p50_celsius"]
        assert technical["p90_celsius"] == chosen["p90_celsius"]
        assert "NDVI" in technical["forecast_time_input_features"]
        assert technical["actual_is_retrospective_evaluation_only"] is True
        assert "observed_LST_Celsius_retrospective" in technical
        assert technical["prediction_error_predicted_minus_observed_celsius"] == (
            chosen["predicted_LST_Celsius"] - chosen["observed_LST_Celsius_retrospective"]
        )


def test_summary_metrics_confusion_and_invalid_selections():
    with TestClient(app) as client:
        summary = client.get("/api/v1/heat-risk/summary", params=DEMO)
        assert summary.status_code == 200
        assert "cells" not in summary.json()["data"]
        assert summary.json()["data"]["counts"]["moderate"] == 391
        metrics = client.get("/api/v1/heat-risk/metrics")
        assert metrics.status_code == 200
        assert metrics.json()["data"]["count"] == 6
        assert metrics.json()["metadata"]["test_data_included"] is False
        confusion = client.get("/api/v1/heat-risk/confusion-matrix", params={"model": "ridge_regression"})
        assert confusion.status_code == 200
        rows = confusion.json()["data"]["confusion_matrix_cells"]
        assert len(rows) == 9
        assert sum(row["count"] for row in rows) == 20078
        assert confusion.json()["data"]["test_data_included"] is False
        unavailable = client.get("/api/v1/heat-risk/map", params={**DEMO, "model": "unsupported"})
        assert unavailable.status_code == 404
        invalid_horizon = client.get("/api/v1/heat-risk/map", params={**DEMO, "horizon_hours": 25})
        assert invalid_horizon.status_code == 400
        missing_target = client.get("/api/v1/heat-risk/map", params={**DEMO, "target_acquisition_time_utc": "2026-07-01T00:00:00Z"})
        assert missing_target.status_code == 404
