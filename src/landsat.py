"""Landsat 8/9 Collection 2 Level-2 surface-temperature extraction."""
from __future__ import annotations

import ee

from src.config import load_config

OUTPUT_COLUMNS = [
    "grid_id", "region_id", "region_name", "latitude", "longitude", "inside_fraction",
    "observation_date", "acquisition_time_utc", "satellite", "source_image_ids",
    "LST_Celsius", "valid_fraction", "LST_uncertainty", "cloud_distance_km",
    "product_generated_ms", "quality_pass",
]
QA_AUDIT_COLUMNS = OUTPUT_COLUMNS + [
    "coverage_without_cloud_screens", "coverage_without_QA_PIXEL",
    "coverage_without_cloud_distance", "coverage_without_temperature_uncertainty",
    "coverage_without_terrain_occlusion", "ST_B10_available_fraction",
]

# CFMASK fill, dilated cloud, cirrus, cloud, cloud shadow, snow.
# QA_RADSAT has no Band 10 saturation flag for Landsat 8/9; bit 11 marks terrain occlusion.
QA_PIXEL_REJECT_BITS = (0, 1, 2, 3, 4, 5)
QA_RADSAT_REJECT_BITS = (11,)
MAX_ST_UNCERTAINTY_K = 2.0
MIN_CLOUD_DISTANCE_KM = 1.0


def _prepare_image(image: ee.Image, qa_audit: bool = False) -> ee.Image:
    qa = image.select("QA_PIXEL")
    clear = ee.Image(1)
    for bit in QA_PIXEL_REJECT_BITS:
        clear = clear.And(qa.bitwiseAnd(1 << bit).eq(0))
    saturation = image.select("QA_RADSAT")
    unsaturated = ee.Image(1)
    for bit in QA_RADSAT_REJECT_BITS:
        unsaturated = unsaturated.And(saturation.bitwiseAnd(1 << bit).eq(0))
    uncertainty = image.select("ST_QA").multiply(0.01).rename("LST_uncertainty")
    cloud_distance = image.select("ST_CDIST").multiply(0.01).rename("cloud_distance_km")
    kelvin = image.select("ST_B10").multiply(0.00341802).add(149.0)
    celsius = kelvin.subtract(273.15).rename("LST_Celsius")
    thermal_present = image.select("ST_B10").mask()
    uncertainty_clear = uncertainty.lte(MAX_ST_UNCERTAINTY_K)
    cloud_distance_clear = cloud_distance.gte(MIN_CLOUD_DISTANCE_KM)
    valid = clear.And(unsaturated).And(thermal_present).And(uncertainty_clear).And(cloud_distance_clear)
    valid_area = ee.Image.pixelArea().updateMask(valid).unmask(0, False).rename("valid_area_m2")
    output = celsius.addBands(uncertainty).addBands(cloud_distance).updateMask(valid).addBands(valid_area)
    if qa_audit:
        pixel_area = ee.Image.pixelArea()
        scenarios = {
            "coverage_without_cloud_screens": unsaturated.And(thermal_present).And(uncertainty_clear),
            "coverage_without_QA_PIXEL": unsaturated.And(thermal_present).And(uncertainty_clear).And(cloud_distance_clear),
            "coverage_without_cloud_distance": clear.And(unsaturated).And(thermal_present).And(uncertainty_clear),
            "coverage_without_temperature_uncertainty": clear.And(unsaturated).And(thermal_present).And(cloud_distance_clear),
            "coverage_without_terrain_occlusion": clear.And(thermal_present).And(uncertainty_clear).And(cloud_distance_clear),
            "ST_B10_available_fraction": thermal_present,
        }
        for name, mask in scenarios.items():
            band = pixel_area.updateMask(mask).unmask(0, False).rename(f"{name}_m2")
            output = output.addBands(band)
    return output.set({
        "_source_id": image.get("system:index"),
        "_acq_ms": image.get("system:time_start"),
        "_generated": image.get("DATE_PRODUCT_GENERATED"),
        "_date": image.get("DATE_ACQUIRED"),
        "_satellite": image.get("SPACECRAFT_ID"),
    })


def build_month_collection(start_date: str, end_date_exclusive: str,
                           qa_audit: bool = False) -> ee.FeatureCollection:
    cfg = load_config()
    grid = ee.FeatureCollection(cfg["gee"]["grid_asset"]).map(
        lambda feature: feature.set("region_name", ee.String(feature.get("region_name")).replace("_", " "))
    )
    scenes = ee.ImageCollection(cfg["gee"]["landsat_collections"][0])
    scenes = scenes.merge(ee.ImageCollection(cfg["gee"]["landsat_collections"][1]))
    scenes = (scenes.filterBounds(ee.FeatureCollection(cfg["gee"]["regions_asset"]).geometry()).filterDate(start_date, end_date_exclusive)
              .filter(ee.Filter.eq("PROCESSING_LEVEL", "L2SP"))
              .map(lambda image: _prepare_image(image, qa_audit)))
    reducer = ee.Reducer.mean().combine(ee.Reducer.sum(), sharedInputs=True)

    def each_image(image: ee.Image) -> ee.FeatureCollection:
        sampled = image.reduceRegions(
            collection=grid, reducer=reducer, crs=cfg["project"]["crs"], scale=30, tileScale=4,
        )
        acq_ms = ee.Number(image.get("_acq_ms"))
        generation_value = ee.Number(image.get("_generated"))
        # DATE_PRODUCT_GENERATED is milliseconds since Unix epoch in the EE catalog.
        def annotate(feature: ee.Feature) -> ee.Feature:
            cell_area = ee.Number(feature.get("cell_area_m2"))
            properties = feature.toDictionary()
            output = feature.set({
            "observation_date": image.get("_date"),
            "acquisition_time_utc": acq_ms,
            "satellite": image.get("_satellite"),
            "source_image_ids": ee.List([image.get("_source_id")]),
            "LST_Celsius": feature.get("LST_Celsius_mean"),
            "valid_fraction": ee.Number(feature.get("valid_area_m2_sum")).divide(cell_area).max(0).min(1),
            "LST_uncertainty": feature.get("LST_uncertainty_mean"),
            "cloud_distance_km": feature.get("cloud_distance_km_mean"),
            "product_generated_ms": generation_value,
            "quality_pass": ee.Number(feature.get("valid_area_m2_sum")).divide(cell_area).gte(cfg["project"]["minimum_valid_fraction"]),
            })
            if qa_audit:
                for name in QA_AUDIT_COLUMNS[len(OUTPUT_COLUMNS):]:
                    area = ee.Number(properties.get(f"{name}_m2_sum"))
                    output = output.set(name, area.divide(cell_area).max(0).min(1))
            return output.select(QA_AUDIT_COLUMNS if qa_audit else OUTPUT_COLUMNS)

        return sampled.map(annotate)

    scene_list = ee.List(scenes.toList(scenes.size()))
    nested_tables = scene_list.map(lambda item: each_image(ee.Image(item)))
    return ee.FeatureCollection(nested_tables).flatten()
