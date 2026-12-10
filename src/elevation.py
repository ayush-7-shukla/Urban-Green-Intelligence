"""Static SRTM elevation extraction for each permanent grid cell."""
from __future__ import annotations

import ee

from src.config import load_config

OUTPUT_COLUMNS = [
    "grid_id", "region_id", "region_name", "latitude", "longitude", "elevation_m", "valid_fraction",
]


def build_elevation_collection() -> ee.FeatureCollection:
    cfg = load_config()
    grid = ee.FeatureCollection(cfg["gee"]["grid_asset"]).map(
        lambda feature: feature.set("region_name", ee.String(feature.get("region_name")).replace("_", " "))
    )
    image = ee.Image(cfg["gee"]["elevation_collection"]).select("elevation").rename("elevation_m")
    valid_area = ee.Image.pixelArea().updateMask(image.mask()).unmask(0, False).rename("valid_area_m2")
    image = image.addBands(valid_area)
    reducer = ee.Reducer.mean().combine(ee.Reducer.sum(), sharedInputs=True)
    sampled = image.reduceRegions(
        collection=grid, reducer=reducer, crs=cfg["project"]["crs"], scale=30, tileScale=4,
    )

    def annotate(feature: ee.Feature) -> ee.Feature:
        fraction = ee.Number(feature.get("valid_area_m2_sum")).divide(
            ee.Number(feature.get("cell_area_m2"))
        ).max(0).min(1)
        return feature.set({"elevation_m": feature.get("elevation_m_mean"), "valid_fraction": fraction}).select(OUTPUT_COLUMNS)

    return sampled.map(annotate)
