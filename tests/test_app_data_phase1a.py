import json
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from src.app_data.common import APP, GEOMETRY, FORECASTING, HISTORICAL, VEGETATION, REPORTS, sha256_file, clean_json_value
from src.app_data.validation import validate_feature_collection, validate_grid_catalog, validate_app_data, validate_local_geometry_and_joins
from src.app_data.prepare_local import _period_summary, _cutoff
from src.app_data.run_app_data_phase1a import _completion_geometry_copy
from src.app_data.export_geometry import (
    GeometrySchemaError, RegionNameValidationError,
    _canonical_region_feature, _validate_region_features, _validate_grid_features,
    _classify_remote_error,
)


def _poly(x=78.0,y=30.0,size=.001):
    return {"type":"Polygon","coordinates":[[[x,y],[x+size,y],[x+size,y+size],[x,y+size],[x,y]]]}

def _fc(tmp_path,features,name="fixture.geojson"):
    path=tmp_path/name;path.write_text(json.dumps({"type":"FeatureCollection","features":features}),encoding="utf-8");return path

def _grid_feature(gid,region="FRI",coords=None):
    return {"type":"Feature","properties":{"grid_id":gid,"region_name":region},"geometry":coords or _poly()}


def _source_region(name, rid):
    return {"type":"Feature", "id": str(rid), "properties": {
        "name": name, "region_id": rid, "area_km2": 4.0
    }, "geometry": _poly()}


def _source_grid(gid="G100_2130_33615"):
    return {"type":"Feature", "properties": {
        "grid_id": gid, "region_id": 1, "region_name": "FRI", "latitude": 30.351817669984122,
        "longitude": 78.01488972158447, "easting": 213050, "northing": 3361550,
        "grid_column": 2130, "grid_row": 33615, "cell_size_m": 100, "cell_area_m2": 10000,
        "centre_inside": True, "inside_fraction": 0.589803512043195,
    }, "geometry": _poly()}


def test_authoritative_region_name_source_property_maps_name_to_region_name():
    mapped = _canonical_region_feature(_source_region("FRI", 1), 0, "region asset")
    assert mapped["properties"]["name"] == "FRI"
    assert mapped["properties"]["region_name"] == "FRI"
    assert mapped["properties"]["region_id"] == 1
    assert mapped["geometry"] == _poly()


def test_authoritative_region_name_normalizes_only_verified_underscore_variant():
    mapped = _canonical_region_feature(_source_region("Clement_Town", 5), 0, "region asset")
    assert mapped["properties"]["region_name"] == "Clement Town"
    assert mapped["properties"]["name"] == "Clement_Town"


def test_region_mapping_rejects_missing_or_unexpected_name_property():
    missing = {"type": "Feature", "properties": {"region_id": 1}, "geometry": _poly()}
    with pytest.raises(GeometrySchemaError, match="missing required source property 'name'"):
        _canonical_region_feature(missing, 0, "region asset")
    with pytest.raises(RegionNameValidationError, match="unrecognized source region name"):
        _canonical_region_feature(_source_region("Unknown Place", 1), 0, "region asset")


def test_region_mapping_rejects_empty_source_name_without_auth_classification():
    with pytest.raises(RegionNameValidationError, match="empty or invalid source property 'name'"):
        _canonical_region_feature(_source_region("", 1), 0, "region asset")
    assert _classify_remote_error(RegionNameValidationError("empty name"), "remote_retrieval")[0] == "blocked_geometry_schema_validation"


def test_region_asset_requires_each_verified_name_once():
    names = ["FRI", "Clock Tower", "ISBT", "Rajpur", "Clement Town", "Rispana"]
    assert len(_validate_region_features([_source_region(n, i + 1) for i, n in enumerate(names)], "regions")) == 6
    with pytest.raises(RegionNameValidationError, match="each of six canonical region names once"):
        _validate_region_features([_source_region("FRI", i + 1) for i in range(6)], "regions")


def test_authoritative_grid_mapping_preserves_id_and_checks_verified_schema():
    out = _validate_grid_features([_source_grid()], "grid asset", expected_count=1)
    assert out[0]["properties"]["grid_id"] == "G100_2130_33615"
    assert out[0]["properties"]["inside_fraction"] == pytest.approx(0.589803512043195)
    incomplete = _source_grid()
    incomplete["properties"].pop("grid_id")
    with pytest.raises(GeometrySchemaError, match=r"missing required source properties \['grid_id'\]"):
        _validate_grid_features([incomplete], "grid asset", expected_count=1)


def test_export_error_classification_keeps_auth_asset_and_schema_failures_distinct():
    assert _classify_remote_error(RuntimeError("Please authorize Earth Engine"), "initialization")[0] == "blocked_earth_engine_authentication"
    assert _classify_remote_error(RuntimeError("Permission denied"), "remote_retrieval")[0] == "blocked_asset_access"
    assert _classify_remote_error(GeometrySchemaError("invalid source property"), "remote_retrieval")[0] == "blocked_geometry_schema_validation"
    assert _classify_remote_error(OSError("disk full"), "local_write")[0] == "blocked_local_file_writing"


def test_geojson_featurecollection_schema_and_wgs84_order(tmp_path):
    f=_fc(tmp_path,[{"type":"Feature","properties":{"name":"FRI"},"geometry":_poly()}])
    r=validate_feature_collection(f,"regions",1,["FRI"])
    assert r["features"]==1 and r["geometry_types"]=={"Polygon":1}
    assert r["bbox_wgs84_lonlat"][0]==78.0


def test_geojson_grid_unique_counts_and_region_names(tmp_path):
    names=[f"R{i}" for i in range(6)]
    features=[_grid_feature(f"g{i}",name,_poly(x=78+i*.001)) for i,name in enumerate(names)]
    r=validate_feature_collection(_fc(tmp_path,features),"grid",6,names)
    assert r["unique_grid_ids"]==6 and len(r["region_names"])==6


def test_geojson_rejects_duplicate_grid_id(tmp_path):
    fs=[_grid_feature("g0"),_grid_feature("g0")]
    with pytest.raises(AssertionError,match="duplicate grid IDs"):
        validate_feature_collection(_fc(tmp_path,fs),"grid",2,["FRI"])


def test_geojson_rejects_null_empty_or_unclosed_geometry(tmp_path):
    f=_fc(tmp_path,[{"type":"Feature","properties":{"name":"FRI"},"geometry":None}])
    with pytest.raises(AssertionError,match="null/empty"):
        validate_feature_collection(f,"regions",1,["FRI"])
    unclosed={"type":"Polygon","coordinates":[[[78,30],[78.1,30],[78.1,30.1],[78,30.1]]]}
    f=_fc(tmp_path,[{"type":"Feature","properties":{"name":"FRI"},"geometry":unclosed}])
    with pytest.raises(AssertionError,match="open/short rings"):
        validate_feature_collection(f,"regions",1,["FRI"])


def test_geojson_rejects_self_intersecting_ring(tmp_path):
    bow={"type":"Polygon","coordinates":[[[78,30],[78.1,30.1],[78,30.1],[78.1,30],[78,30]]]}
    f=_fc(tmp_path,[{"type":"Feature","properties":{"name":"FRI"},"geometry":bow}])
    with pytest.raises(AssertionError,match="self-intersecting"):
        validate_feature_collection(f,"regions",1,["FRI"])


def test_geojson_rejects_coordinate_order_or_wrong_geography(tmp_path):
    f=_fc(tmp_path,[{"type":"Feature","properties":{"name":"FRI"},"geometry":_poly(x=30,y=78)}])
    with pytest.raises(AssertionError,match="unexpected geography"):
        validate_feature_collection(f,"regions",1,["FRI"])


def test_existing_grid_catalog_counts_and_source_metadata():
    g=pd.read_parquet(GEOMETRY/"grid_catalog.parquet")
    result=validate_grid_catalog(g)
    assert result["rows"]==2400 and set(result["region_counts"].values())=={400}
    assert g.elevation_m.notna().all()


def test_validation_predictions_join_to_catalog_and_preserve_unique_keys():
    g=pd.read_parquet(GEOMETRY/"grid_catalog.parquet")
    p=pd.read_parquet(FORECASTING/"archived_validation_predictions.parquet")
    assert p.grid_id.isin(g.grid_id).all()
    assert not p.duplicated(["model_name","record_id"]).any()
    assert p.groupby("model_name").record_id.nunique().eq(20078).all()


def test_forecast_record_actual_and_error_calculations_are_consistent():
    p=pd.read_parquet(FORECASTING/"archived_validation_predictions.parquet",columns=["record_id","model_name","actual_LST_Celsius","predicted_LST_Celsius","signed_error_Celsius","absolute_error_Celsius"])
    assert np.allclose(p.signed_error_Celsius,p.predicted_LST_Celsius-p.actual_LST_Celsius,atol=1e-9)
    assert np.allclose(p.absolute_error_Celsius,np.abs(p.signed_error_Celsius),atol=1e-9)
    assert p.groupby("record_id").actual_LST_Celsius.nunique().max()==1


def test_forecast_horizons_and_timestamp_interval():
    p=pd.read_parquet(FORECASTING/"archived_validation_predictions.parquet",columns=["forecast_issue_time","target_time","forecast_horizon_hours"])
    assert set(p.forecast_horizon_hours.unique())=={24,48,72}
    diff=(pd.to_datetime(p.target_time,utc=True)-pd.to_datetime(p.forecast_issue_time,utc=True)).dt.total_seconds()/3600
    assert np.allclose(diff,p.forecast_horizon_hours,atol=1e-8)


def test_availability_matrix_matches_observed_combinations():
    obj=json.loads((FORECASTING/"availability_matrix.json").read_text(encoding="utf-8"))
    cov=pd.read_csv(FORECASTING/"coverage_summary.csv")
    assert len(obj["combinations"])==len(cov)==522
    assert all(1<=int(x["available_grid_cells"])<=400 for x in obj["combinations"])
    assert not (obj["test_included"] or any(pd.isna(x["coverage_pct"]) for x in obj["combinations"]))


def test_map_response_has_actual_values_and_represents_missing_as_counts():
    d=json.loads((APP/"samples/map_response_sample.json").read_text(encoding="utf-8"))
    assert d["mode"]=="Archived validation forecast demonstration"
    assert 1<=d["available_grid_cells"]<=400 and d["missing_grid_cells"]==400-d["available_grid_cells"]
    assert all("predicted_LST_Celsius" in c and "grid_id" in c for c in d["cells"])


def test_demo_metadata_disambiguates_benchmark_roles():
    d=json.loads((APP/"models/model_registry.json").read_text(encoding="utf-8"))
    ids={x["model_id"] for x in d["models"]}
    assert ids=={"historical_climatology","persistence","linear_regression","ridge_regression","random_forest","xgboost"}
    lookup={x["model_id"]:x for x in d["models"]}
    assert lookup["ridge_regression"]["recommended_experimental_ml_model"]
    assert lookup["historical_climatology"]["strongest_overall_validation_benchmark"]
    assert lookup["xgboost"]["lowest_row_level_validation_MAE_among_learned_ML_models"]


def test_historical_observation_outputs_stop_before_test_date():
    cutoff=_cutoff()
    hist=pd.read_parquet(HISTORICAL/"lst_acquisition_summary.parquet",columns=["acquisition_time_utc"])
    assert pd.to_datetime(hist.acquisition_time_utc,utc=True).max()<cutoff
    for p in VEGETATION.joinpath("grid_observations").glob("*.parquet"):
        d=pd.read_parquet(p,columns=["observation_date"])
        assert pd.to_datetime(d.observation_date,utc=True).max()<cutoff


def test_period_summaries_weight_acquisitions_not_source_rows():
    a=pd.DataFrame({"region_name":["R","R","R"],"acquisition_time_utc":pd.to_datetime(["2020-01-01","2020-01-01","2020-01-02"],utc=True),
      "year":[2020]*3,"month":[1]*3,"season":["winter"]*3,"accepted_grid_cells":[10,10,5],"coverage_pct":[2.5,2.5,1.25],"x_mean":[1.,1.,3.]})
    # One row per acquisition is required by the period aggregator.
    a=a.drop_duplicates("acquisition_time_utc")
    r=_period_summary(a,["x"],"monthly")
    assert r.iloc[0].x_mean_equal_acquisition==2.0 and r.iloc[0].contributing_acquisitions==2


def test_app_json_has_no_nonstandard_infinities():
    for p in APP.rglob("*.json"):
        obj=json.loads(p.read_text(encoding="utf-8"),parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
        assert obj is not None
    assert clean_json_value(float("inf")) is None


def test_app_manifest_paths_and_checksums_are_current():
    m=json.loads((APP/"APP_DATA_MANIFEST.json").read_text(encoding="utf-8"))
    assert m["artifact_count"]==len(m["artifacts"]) and m["manifest_excludes_own_checksum"]
    for a in m["artifacts"]:
        p=APP/a["relative_path"]
        assert p.exists() and sha256_file(p)==a["sha256"]
        assert "test" in a["test_isolation_status"].lower()


def test_test_isolation_report_and_manifest_do_not_expose_test_rows():
    run=json.loads((REPORTS/"run_summary.json").read_text(encoding="utf-8"))
    assert run["test_rows_opened"] is False and run["test_targets_parsed"] is False
    m=json.loads((APP/"APP_DATA_MANIFEST.json").read_text(encoding="utf-8"))
    assert all("test" not in Path(a["relative_path"]).name.lower() for a in m["artifacts"])
    assert not (APP/"test").exists()


def test_source_artifact_hashes_unchanged_by_app_preparation():
    audit=json.loads((REPORTS/"source_audit.json").read_text(encoding="utf-8"))
    prefixes=("data/final/splits/UGI_Train","data/final/splits/UGI_Validation","data/final/metadata/UGI_Train","data/final/metadata/UGI_Validation","data/processed/sentinel2/","data/processed/landsat/","data/processed/historical/","data/raw/grid/","data/predictions/ml_phase1/","data/predictions/ml_phase2/","models/ml_phase1_v1/","models/ml_phase2_v1/")
    sources=[x for x in audit["files"] if x.get("exists") and x["path"].startswith(prefixes)]
    assert len(sources)>=40
    for x in sources: assert sha256_file(Path(x["path"]))==x["sha256"],x["path"]


def test_contract_and_scenarios_reflect_implemented_api():
    contract=Path("docs/application/API_CONTRACT.md").read_text(encoding="utf-8")
    assert "implemented and integration-tested" in contract.lower() and "/api/v1/forecasts/map" in contract and "/api/v1/inference/archived" in contract
    assert "Archived validation forecast demonstration" in contract
    scenarios=Path("docs/application/DEMO_SCENARIOS.md").read_text(encoding="utf-8")
    assert "five-minute walkthrough" in scenarios.lower() and "ridge_regression" in scenarios


def test_geometry_block_is_explicit_and_no_fake_geojson_created():
    summary=json.loads((REPORTS/"run_summary.json").read_text(encoding="utf-8"))
    if summary["geometry_status"]=="blocked_authentication":
        assert summary["status"]=="conditionally_ready_geometry_blocked"
        assert not (GEOMETRY/"grid_100m.geojson").exists()
        assert not (GEOMETRY/"study_regions.geojson").exists()


def test_source_grid_centers_and_area_are_projected_metadata_not_polygons():
    g=pd.read_parquet(GEOMETRY/"grid_catalog.parquet")
    assert g.cell_size_m.eq(100).all() and g.grid_area_m2.eq(10000).all()
    assert g.inside_fraction.between(0,1).all()
    assert g.grid_id.nunique()==2400


def test_actual_exported_geometry_and_prediction_polygon_integration():
    catalog=pd.read_parquet(GEOMETRY/"grid_catalog.parquet")
    forecasts=pd.read_parquet(FORECASTING/"archived_validation_predictions.parquet")
    result=validate_local_geometry_and_joins(catalog,forecasts,preview=False)
    assert result["status"]=="PASS"
    assert result["grid"]["features"]==2400 and result["grid"]["unique_grid_ids"]==2400
    assert set(result["region_grid_counts"].values())=={400}
    assert result["grid_overlap_audit"]["positive_area_overlap_count"]==0
    assert result["study_region_overlap_audit"]["positive_area_overlap_count"]==0
    assert result["prediction_polygon_join"]=={
        "prediction_rows":120468,"unmatched_polygon_grid_ids":0,"region_mismatches":0,
        "row_multiplication":0,"duplicate_model_record_keys":0,"every_grid_matches_one_polygon":True}
    assert result["demo"]["rows"]==result["demo"]["unique_grid_ids"]==400


def test_successful_local_validation_cannot_generate_blocked_completion_copy():
    report=_completion_geometry_copy({"status":"blocked_earth_engine_authentication"},{"status":"PASS"})
    assert report["ready"] is True
    assert "complete" in report["status"].lower()
    assert report["blocked_section"]==""
    assert "blocked" not in report["decision"].lower()
