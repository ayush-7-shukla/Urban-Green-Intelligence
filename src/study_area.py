"""Read-only verification and local caching of the authoritative GEE assets."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import ee
import pandas as pd

from src.config import load_config
from src.quality_control import validate_grid_metadata

EXPECTED_REGION_NAMES = {"FRI", "Clock Tower", "ISBT", "Rajpur", "Clement Town", "Rispana"}
GRID_PROPERTIES = [
    "grid_id", "region_id", "region_name", "latitude", "longitude", "easting", "northing",
    "grid_column", "grid_row", "cell_size_m", "cell_area_m2", "centre_inside", "inside_fraction",
]


def verify_assets() -> dict[str, Any]:
    """Check asset access, expected region/grid counts, metadata, and projected cell area."""
    cfg = load_config()
    gee = cfg["gee"]
    regions = ee.FeatureCollection(gee["regions_asset"])
    grid = ee.FeatureCollection(gee["grid_asset"])

    region_rows = regions.select(["name", "region_id", "area_km2"]).getInfo()["features"]
    normalize_region_name = lambda value: str(value).replace("_", " ")
    asset_region_names = sorted({f["properties"].get("name") for f in region_rows})
    region_names = sorted({normalize_region_name(f["properties"].get("name")) for f in region_rows})
    region_ids = sorted({str(f["properties"].get("region_id")) for f in region_rows})
    region_pairs = {
        (str(feature["properties"].get("region_id")), normalize_region_name(feature["properties"].get("name")))
        for feature in region_rows
    }
    if len(region_rows) != 6 or set(region_names) != EXPECTED_REGION_NAMES:
        raise ValueError(f"Expected six named regions {sorted(EXPECTED_REGION_NAMES)}, got {region_names}")
    region_areas = [float(feature["properties"]["area_km2"]) for feature in region_rows]
    total_region_area = sum(region_areas)
    if abs(total_region_area - 24.02424515030155) > 1e-6:
        raise ValueError(f"Region area sum differs from verified reference: {total_region_area} km²")
    crs = ee.Projection(cfg["project"]["crs"])
    projected_areas = regions.map(lambda feature: feature.set(
        "_area_m2", feature.geometry().area(maxError=1, proj=crs)
    ))
    summed_polygon_area = ee.Number(projected_areas.aggregate_sum("_area_m2"))
    union_area = regions.geometry().area(maxError=1, proj=crs)
    overlap_area_m2 = summed_polygon_area.subtract(union_area).abs().getInfo()
    if overlap_area_m2 > 1.0:
        raise ValueError(f"Study region polygons overlap by approximately {overlap_area_m2} m²")

    metadata = grid.select(GRID_PROPERTIES).getInfo()
    rows = [feature["properties"] for feature in metadata["features"]]
    frame = pd.DataFrame(rows)
    frame["region_name"] = frame["region_name"].astype(str).str.replace("_", " ", regex=False)
    validate_grid_metadata(frame, expected_regions=EXPECTED_REGION_NAMES)
    grid_pairs = {(str(row.region_id), str(row.region_name)) for row in frame[["region_id", "region_name"]].drop_duplicates().itertuples(index=False)}
    if grid_pairs != region_pairs:
        raise ValueError(f"Grid region ID/name assignments differ from authoritative region asset: {grid_pairs ^ region_pairs}")
    grid_ids = frame["grid_id"].astype(str)
    if len(frame) != 2400 or grid_ids.nunique() != 2400:
        raise ValueError(f"Expected 2,400 unique grid IDs; rows={len(frame)}, unique={grid_ids.nunique()}")

    # Geometry is transformed and measured in the declared analysis CRS; the exported
    # feature table itself is not treated as a projected raster.
    sample = grid.limit(20).map(lambda feature: feature.set({
        "_measured_area_m2": feature.geometry().area(maxError=1, proj=crs),
        "_center_easting": feature.geometry().centroid(maxError=1, proj=crs).coordinates().get(0),
        "_center_northing": feature.geometry().centroid(maxError=1, proj=crs).coordinates().get(1),
    })).select(["easting", "northing", "_measured_area_m2", "_center_easting", "_center_northing"]).getInfo()
    samples = [feature["properties"] for feature in sample["features"]]
    area_sample = [item["_measured_area_m2"] for item in samples]
    measured_grid = grid.map(lambda feature: feature.set(
        "_measured_area_m2", feature.geometry().area(maxError=1, proj=crs)
    ).set("_center_error_m", ee.Number(feature.geometry().centroid(maxError=1, proj=crs).coordinates().get(0))
          .subtract(ee.Number(feature.get("easting"))).abs().max(
              ee.Number(feature.geometry().centroid(maxError=1, proj=crs).coordinates().get(1))
              .subtract(ee.Number(feature.get("northing"))).abs())))
    area_stats = measured_grid.aggregate_stats("_measured_area_m2").getInfo()
    max_area_deviation = max(abs(float(area_stats["min"]) - 10000.0), abs(float(area_stats["max"]) - 10000.0))
    # WGS84/geodesic feature edges transform with small sub-percent area variation;
    # the asset's projected cell_area_m2 remains exactly 10,000 for all 2,400 cells.
    if max_area_deviation > 100.0:
        raise ValueError(f"Projected geometry area differs by over 1% from 10,000 m²: {area_stats}")

    center_errors = [
        max(abs(float(item["easting"]) - float(item["_center_easting"])),
            abs(float(item["northing"]) - float(item["_center_northing"])))
        for item in samples
    ]
    center_error_max = float(measured_grid.aggregate_max("_center_error_m").getInfo())
    if center_error_max > 1.0:
        raise ValueError(f"Grid center properties do not match centroids in {cfg['project']['crs']}: {center_errors}")
    result = {
        "regions_count": len(region_rows),
        "asset_region_names": asset_region_names,
        "region_names": region_names,
        "region_ids": region_ids,
        "region_area_km2": {normalize_region_name(feature["properties"]["name"]): float(feature["properties"]["area_km2"]) for feature in region_rows},
        "total_region_area_km2": total_region_area,
        "region_overlap_area_m2": overlap_area_m2,
        "grid_rows": len(frame),
        "unique_grid_ids": int(grid_ids.nunique()),
        "duplicate_grid_ids": int(grid_ids.duplicated().sum()),
        "grid_regions": sorted(frame["region_name"].dropna().astype(str).unique().tolist()),
        "verified_analysis_crs": cfg["project"]["crs"],
        "projected_area_sample_m2": [round(float(v), 2) for v in area_sample],
        "projected_geometry_area_stats_m2": {key: area_stats[key] for key in ("min", "mean", "max", "total_count")},
        "projected_geometry_max_area_deviation_from_nominal_m2": max_area_deviation,
        "projected_center_error_max_m": center_error_max,
        "cell_area_property_unique": sorted(frame["cell_area_m2"].dropna().astype(float).unique().tolist()),
        "cell_size_property_unique": sorted(frame["cell_size_m"].dropna().astype(float).unique().tolist()),
        "inside_fraction_min": float(frame["inside_fraction"].min()),
        "inside_fraction_max": float(frame["inside_fraction"].max()),
        "required_properties": GRID_PROPERTIES,
    }
    return result


def cache_grid_metadata(output_dir: str | Path = "data/raw/grid") -> pd.DataFrame:
    cfg = load_config()
    fc = ee.FeatureCollection(cfg["gee"]["grid_asset"])
    response = fc.select(GRID_PROPERTIES).getInfo()
    frame = pd.DataFrame([feature["properties"] for feature in response["features"]])
    frame["region_name"] = frame["region_name"].astype(str).str.replace("_", " ", regex=False)
    validate_grid_metadata(frame, expected_regions=EXPECTED_REGION_NAMES)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    frame.to_csv(out / "grid_metadata.csv", index=False)
    frame.to_parquet(out / "grid_metadata.parquet", index=False)
    return frame


def write_verification_report(output_path: str | Path = "reports/spatial_asset_verification.json") -> dict[str, Any]:
    result = verify_assets()
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    cache_grid_metadata()
    return result
