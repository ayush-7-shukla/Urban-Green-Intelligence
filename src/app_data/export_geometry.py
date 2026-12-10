"""Export authoritative Earth Engine geometry without rebuilding it."""
from __future__ import annotations

import json
from pathlib import Path

from src.app_data.common import ROOT, GEOMETRY, atomic_json
from src.config import load_config
from src.study_area import GRID_PROPERTIES, EXPECTED_REGION_NAMES


class GeometrySchemaError(ValueError):
    """An authoritative asset feature does not match its verified schema."""


class RegionNameValidationError(GeometrySchemaError):
    """The source region names do not map exactly to the known study regions."""


def _properties(feature: dict, asset: str, feature_index: int) -> dict:
    props = feature.get("properties")
    if not isinstance(props, dict):
        raise GeometrySchemaError(
            f"{asset}: feature index {feature_index} has no properties object; stage=source_schema"
        )
    return props


def _canonical_region_feature(feature: dict, index: int, asset: str) -> dict:
    """Map verified GEE `name` to canonical `region_name`, retaining source props."""
    props = _properties(feature, asset, index)
    if "name" not in props:
        raise GeometrySchemaError(
            f"{asset}: missing required source property 'name' on feature {feature.get('id', index)}; "
            f"available properties={sorted(props)}; stage=region_property_mapping"
        )
    source_name = props["name"]
    if not isinstance(source_name, str) or not source_name.strip():
        raise RegionNameValidationError(
            f"{asset}: empty or invalid source property 'name' on feature {feature.get('id', index)}; "
            f"available properties={sorted(props)}; stage=region_name_validation"
        )
    canonical = source_name.strip().replace("_", " ")
    if canonical not in EXPECTED_REGION_NAMES:
        raise RegionNameValidationError(
            f"{asset}: unrecognized source region name {source_name!r} on feature {feature.get('id', index)}; "
            f"expected={sorted(EXPECTED_REGION_NAMES)}; available properties={sorted(props)}; "
            "stage=region_name_validation"
        )
    out = dict(feature)
    out_props = dict(props)
    out_props["region_name"] = canonical
    out_props["region_slug"] = canonical.lower().replace(" ", "_")
    out["properties"] = out_props
    return out


def _validate_region_features(features: list[dict], asset: str) -> list[dict]:
    mapped = [_canonical_region_feature(f, i, asset) for i, f in enumerate(features)]
    names = [f["properties"]["region_name"] for f in mapped]
    if len(mapped) != 6 or set(names) != EXPECTED_REGION_NAMES or len(set(names)) != 6:
        raise RegionNameValidationError(
            f"{asset}: expected each of six canonical region names once; got {sorted(names)}; "
            "stage=region_name_validation"
        )
    for i, f in enumerate(mapped):
        props = f["properties"]
        if "region_id" not in props:
            raise GeometrySchemaError(
                f"{asset}: missing required source property 'region_id' on feature {f.get('id', i)}; "
                f"available properties={sorted(props)}; stage=region_property_mapping"
            )
    return mapped


def _validate_grid_features(features: list[dict], asset: str, expected_count: int = 2400) -> list[dict]:
    required = set(GRID_PROPERTIES)
    seen = set()
    mapped = []
    for i, feature in enumerate(features):
        props = _properties(feature, asset, i)
        missing = sorted(required - set(props))
        if missing:
            raise GeometrySchemaError(
                f"{asset}: missing required source properties {missing} on feature {feature.get('id', i)}; "
                f"available properties={sorted(props)}; stage=grid_property_mapping"
            )
        gid = str(props["grid_id"])
        if not gid or gid == "None" or gid in seen:
            raise GeometrySchemaError(
                f"{asset}: missing or duplicate source grid_id {gid!r} on feature {feature.get('id', i)}; "
                "stage=grid_identity_validation"
            )
        seen.add(gid)
        region = str(props["region_name"]).strip().replace("_", " ")
        if region not in EXPECTED_REGION_NAMES:
            raise RegionNameValidationError(
                f"{asset}: unrecognized grid region_name {props['region_name']!r} for grid_id={gid}; "
                f"available properties={sorted(props)}; stage=grid_region_validation"
            )
        out = dict(feature)
        out_props = dict(props)
        out_props["region_name"] = region
        out_props["region_slug"] = region.lower().replace(" ", "_")
        out["properties"] = out_props
        mapped.append(out)
    if len(mapped) != expected_count:
        raise GeometrySchemaError(
            f"{asset}: expected {expected_count} grid features, got {len(mapped)}; stage=grid_identity_validation"
        )
    return mapped


def _classify_remote_error(exc: Exception, stage: str) -> tuple[str, str | None]:
    message = str(exc)
    lower = message.lower()
    if isinstance(exc, GeometrySchemaError):
        return "blocked_geometry_schema_validation", None
    if stage == "local_write":
        return "blocked_local_file_writing", None
    if any(token in lower for token in ("authorize", "authentication", "credentials", "not initialized")):
        return "blocked_earth_engine_authentication", (
            "Run the export command from the authenticated project PowerShell session; do not copy credentials into the project."
        )
    if any(token in lower for token in ("permission", "forbidden", "not found", "asset does not exist")):
        return "blocked_asset_access", None
    if stage == "initialization":
        return "blocked_earth_engine_initialization", None
    return "blocked_remote_retrieval", None


def export_authoritative_geometry(force: bool = False) -> dict:
    """Fetch original features; never substitutes or reconstructs geometry."""
    cfg = load_config()
    regions_asset = cfg["gee"]["regions_asset"]
    grid_asset = cfg["gee"]["grid_asset"]
    region_path = GEOMETRY / "study_regions.geojson"
    grid_path = GEOMETRY / "grid_100m.geojson"
    if not force and region_path.exists() and grid_path.exists():
        r = json.loads(region_path.read_text(encoding="utf-8"))
        g = json.loads(grid_path.read_text(encoding="utf-8"))
        if len(r.get("features", [])) == 6 and len(g.get("features", [])) == 2400:
            return {"status": "reused_verified_candidate", "regions": 6, "grid_cells": 2400,
                    "paths": [str(region_path), str(grid_path)]}

    stage = "initialization"
    try:
        import ee
        from src.gee_client import initialize
        initialize(cfg["gee"]["cloud_project"])
        stage = "remote_retrieval"
        region_fc = ee.FeatureCollection(regions_asset)
        grid_fc = ee.FeatureCollection(grid_asset)
        region_count = int(region_fc.size().getInfo())
        grid_count = int(grid_fc.size().getInfo())
        if region_count != 6 or grid_count != 2400:
            raise GeometrySchemaError(
                f"Authoritative asset counts mismatch: regions={region_count}, grid={grid_count}; stage=count_validation"
            )
        region_info = region_fc.select(["name", "region_id", "area_km2"]).getInfo()
        region_features = _validate_region_features(region_info.get("features", []), regions_asset)

        # Existing metadata provides the six source region IDs; it is only used to batch the original asset.
        import pandas as pd
        catalog = pd.read_parquet(ROOT / "data/raw/grid/grid_metadata.parquet")
        source_region_ids = sorted(pd.to_numeric(catalog.region_id).unique())
        chunks = []
        for rid in source_region_ids:
            subset = grid_fc.filter(ee.Filter.eq("region_id", int(rid))).select(GRID_PROPERTIES)
            response = subset.getInfo()
            batch = response.get("features", [])
            if len(batch) != 400:
                raise GeometrySchemaError(
                    f"{grid_asset}: expected 400 features for source region_id={rid}, got {len(batch)}; "
                    "stage=region_batch_count"
                )
            chunks.extend(batch)
        grid_features = _validate_grid_features(chunks, grid_asset)
        region_pairs = {(str(f["properties"]["region_id"]), f["properties"]["region_name"])
                        for f in region_features}
        grid_pairs = {(str(f["properties"]["region_id"]), f["properties"]["region_name"])
                      for f in grid_features}
        if grid_pairs != region_pairs:
            raise RegionNameValidationError(
                f"Grid and region asset assignments differ: {sorted(grid_pairs ^ region_pairs)}; "
                "stage=region_assignment_validation"
            )

        region_fc_json = {"type": "FeatureCollection", "features": region_features}
        grid_fc_json = {"type": "FeatureCollection", "features": grid_features}
        stage = "local_write"
        atomic_json(region_path, region_fc_json)
        atomic_json(grid_path, grid_fc_json)
        return {"status": "geometry_export_complete", "region_asset": regions_asset, "grid_asset": grid_asset,
                "regions": 6, "grid_cells": 2400, "region_path": region_path.relative_to(ROOT).as_posix(),
                "grid_path": grid_path.relative_to(ROOT).as_posix(), "region_bytes": region_path.stat().st_size,
                "grid_bytes": grid_path.stat().st_size, "region_source_name_property": "name",
                "region_canonical_name_property": "region_name", "grid_source_region_property": "region_name",
                "grid_property_names": GRID_PROPERTIES,
                "retrieval": "Earth Engine getInfo; regions in one request, grid in six source-region batches",
                "geometry_recreated": False, "credential_or_asset_error": None, "next_action": None}
    except Exception as exc:
        status, pending_action = _classify_remote_error(exc, stage)
        return {"status": status, "regions": None, "grid_cells": None,
                "credential_or_asset_error": f"{type(exc).__name__}: {str(exc).splitlines()[0]}",
                "error_type": type(exc).__name__, "error_stage": stage,
                "next_action": pending_action}
