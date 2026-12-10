from __future__ import annotations

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from src.heat_risk.calibration import (
    MINIMUM_SUPPORT,
    calibrate_seasons,
    collapse_grid_acquisition_duplicates,
    load_eligible_historical,
    season_for_month,
    validation_issue_cutoff,
    weighted_inverse_cdf,
)


def test_meteorological_season_assignment():
    assert [season_for_month(m) for m in (12, 1, 2)] == ["DJF"] * 3
    assert [season_for_month(m) for m in (3, 4, 5)] == ["MAM"] * 3
    assert [season_for_month(m) for m in (6, 7, 8)] == ["JJA"] * 3
    assert [season_for_month(m) for m in (9, 10, 11)] == ["SON"] * 3


def test_weighted_inverse_empirical_cdf_convention():
    assert weighted_inverse_cdf([1, 2, 3, 4], [1, 1, 1, 1], 0.50) == 2
    assert weighted_inverse_cdf([1, 2, 3], [0.2, 0.4, 0.4], 0.50) == 2
    assert weighted_inverse_cdf([1, 2, 3], [1, 1, 1], 0.90) == 3


def test_duplicate_grid_acquisition_rows_use_median():
    ts = pd.Timestamp("2025-05-10T05:00:00Z")
    frame = pd.DataFrame({
        "grid_id": ["g1", "g1", "g2"], "region_id": [1, 1, 1],
        "region_name": ["FRI"] * 3, "acquisition_time": [ts] * 3,
        "available_at": [ts + pd.Timedelta(hours=24)] * 3,
        "LST_Celsius": [20.0, 22.0, 30.0],
    })
    result = collapse_grid_acquisition_duplicates(frame)
    assert len(result) == 2
    assert result.loc[result.grid_id.eq("g1"), "LST_Celsius"].item() == 21.0
    assert result.loc[result.grid_id.eq("g1"), "duplicate_source_rows"].item() == 2


def test_support_gate_returns_unavailable_for_unsupported_seasons():
    rows = []
    for acq_i in range(5):
        ts = pd.Timestamp(f"2024-04-{acq_i + 1:02d}T05:00:00Z")
        for grid_i in range(100):
            rows.append({
                "grid_id": f"g{grid_i}", "region_name": "FRI",
                "acquisition_time": ts, "available_at": ts + pd.Timedelta(hours=1),
                "season": "MAM", "LST_Celsius": 20.0 + acq_i + grid_i / 1000,
            })
    thresholds, support, _ = calibrate_seasons(pd.DataFrame(rows))
    mam = thresholds.set_index("season").loc["MAM"]
    assert support["seasons"]["MAM"]["support_status"] == "supported"
    assert support["seasons"]["MAM"]["distinct_acquisitions"] == MINIMUM_SUPPORT["distinct_acquisitions"]
    assert np.isfinite(mam.p50_celsius) and mam.p50_celsius < mam.p90_celsius
    for season in ("DJF", "JJA", "SON"):
        row = thresholds.set_index("season").loc[season]
        assert row.threshold_status == "insufficient_historical_support"
        assert pd.isna(row.p50_celsius) and pd.isna(row.p90_celsius)


def test_acquisition_weighting_prevents_one_large_scene_from_domination():
    rows = []
    times = [pd.Timestamp(f"2024-04-{day:02d}T05:00:00Z") for day in range(1, 6)]
    for grid_i in range(500):
        rows.append({"grid_id": f"dense-{grid_i}", "region_name": "FRI", "acquisition_time": times[0],
                     "available_at": times[0]+pd.Timedelta(hours=1), "season": "MAM", "LST_Celsius": 0.0})
    for acq_i, value in enumerate((10.0, 20.0, 30.0, 40.0), start=1):
        rows.append({"grid_id": f"sparse-{acq_i}", "region_name": "FRI", "acquisition_time": times[acq_i],
                     "available_at": times[acq_i]+pd.Timedelta(hours=1), "season": "MAM", "LST_Celsius": value})
    thresholds, support, _ = calibrate_seasons(pd.DataFrame(rows))
    mam = thresholds.set_index("season").loc["MAM"]
    assert support["seasons"]["MAM"]["distinct_acquisitions"] == 5
    assert mam.p50_celsius == 20.0
    assert mam.p90_celsius == 40.0
    assert mam.unweighted_p50_diagnostic_celsius == 0.0


def test_cutoff_comes_from_frozen_validation_issue_metadata(tmp_path):
    path = tmp_path / "split.csv"
    pd.DataFrame([
        {"split": "train", "earliest_issue": "2025-01-01T00:00:00Z"},
        {"split": "validation", "earliest_issue": "2026-01-22T05:18:33.033Z"},
        {"split": "test", "earliest_issue": "2026-05-22T05:00:00Z"},
    ]).to_csv(path, index=False)
    assert validation_issue_cutoff(path) == pd.Timestamp("2026-01-22T05:18:33.033Z")


def test_historical_eligibility_requires_quality_acquisition_and_availability_before_cutoff(tmp_path):
    cutoff = pd.Timestamp("2026-01-22T05:18:33.033Z")
    rows = [
        # eligible
        ("g1", 1, "FRI", "2025-04-01T00:00:00Z", "2025-04-02T00:00:00Z", 20.0, True),
        # generation + 24h equals cutoff: excluded by strict availability boundary
        ("g2", 1, "FRI", "2026-01-21T00:00:00Z", "2026-01-21T05:18:33.033Z", 21.0, True),
        # acquisition equals cutoff: excluded
        ("g3", 1, "FRI", "2026-01-22T05:18:33.033Z", "2026-01-20T00:00:00Z", 22.0, True),
        # failed quality gate: excluded
        ("g4", 1, "FRI", "2025-04-01T00:00:00Z", "2025-04-02T00:00:00Z", 23.0, False),
    ]
    table = pd.DataFrame(rows, columns=["grid_id", "region_id", "region_name", "acq", "gen", "LST_Celsius", "quality_pass"])
    table["acquisition_time_utc"] = pd.to_datetime(table.pop("acq"), utc=True, format="mixed").astype("int64") // 1_000
    table["product_generated_ms"] = pd.to_datetime(table.pop("gen"), utc=True, format="mixed").astype("int64") // 1_000
    folder = tmp_path / "year=2025"
    folder.mkdir()
    pq.write_table(pa.Table.from_pandas(table, preserve_index=False), folder / "landsat_test_clean.parquet")
    eligible, audit = load_eligible_historical(cutoff, source_root=tmp_path)
    assert len(eligible) == 1
    assert eligible.iloc[0].grid_id == "g1"
    assert audit["eligible_before_cutoff_rows"] == 1
    assert audit["eligible_after_duplicate_collapse"] == 1
