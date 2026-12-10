"""Daily Sentinel-2 SR processing over the permanent 100 m grid."""
from __future__ import annotations

from datetime import date

import ee

from src.config import load_config

GRID_COLUMNS = [
    "grid_id", "region_id", "region_name", "latitude", "longitude", "inside_fraction",
]
OUTPUT_COLUMNS = GRID_COLUMNS + [
    "observation_date", "earliest_acquisition_ms", "latest_acquisition_ms", "source_image_ids",
    "granule_count", "earliest_generation_ms", "latest_generation_ms", "NDVI", "NDBI", "NDWI",
    "valid_fraction", "quality_pass",
]


def _prepare_image(image: ee.Image) -> ee.Image:
    cfg = load_config()
    target_projection = ee.Projection(cfg["project"]["crs"]).atScale(20)
    high_res = image.select(["B2", "B3", "B4", "B8"]).reduceResolution(
        reducer=ee.Reducer.mean(), maxPixels=64
    ).reproject(crs=target_projection)
    swir = image.select("B11").reproject(crs=target_projection)
    scl = image.select("SCL").reproject(crs=target_projection)
    reflectance = high_res.addBands(swir).multiply(0.0001)
    clear = scl.eq(4).Or(scl.eq(5)).Or(scl.eq(6))
    common_valid = clear.And(reflectance.mask().reduce(ee.Reducer.min()))
    scaled = reflectance.updateMask(common_valid)
    red, green, nir, swir1 = scaled.select("B4"), scaled.select("B3"), scaled.select("B8"), scaled.select("B11")
    common_valid = (common_valid.And(nir.add(red).neq(0))
                    .And(swir1.add(nir).neq(0))
                    .And(green.add(nir).neq(0)))
    scaled = scaled.updateMask(common_valid)
    red, green, nir, swir1 = scaled.select("B4"), scaled.select("B3"), scaled.select("B8"), scaled.select("B11")
    ndvi = nir.subtract(red).divide(nir.add(red)).rename("NDVI")
    ndbi = swir1.subtract(nir).divide(swir1.add(nir)).rename("NDBI")
    ndwi = green.subtract(nir).divide(green.add(nir)).rename("NDWI")
    # Keep each granule masked until after the daily mosaic. Filling granule
    # gaps before mosaic would let zero-valued gaps cover valid neighboring
    # granules. The daily mosaic is zero-filled immediately before reduction.
    index_sums = ndvi.addBands(ndbi).addBands(ndwi).updateMask(common_valid)
    valid_pixel = ee.Image.constant(1).updateMask(common_valid).rename("valid_pixel")
    valid_area = ee.Image.pixelArea().updateMask(common_valid).rename("valid_area_m2")
    source_date = ee.Date(image.get("system:time_start")).format("YYYY-MM-dd")
    return index_sums.addBands(valid_pixel).addBands(valid_area).set({
        "_date": source_date,
        "_acq_ms": image.get("system:time_start"),
        "_generation_ms": image.get("GENERATION_TIME"),
        "_source_id": image.get("system:index"),
    })


def build_month_collection(start_date: str, end_date_exclusive: str) -> ee.FeatureCollection:
    cfg = load_config()
    images = (ee.ImageCollection(cfg["gee"]["sentinel2_collection"])
              .filterBounds(ee.FeatureCollection(cfg["gee"]["regions_asset"]).geometry())
              .filterDate(start_date, end_date_exclusive)
              .map(_prepare_image))
    dates = ee.List(images.aggregate_array("_date")).distinct().sort()
    grid = ee.FeatureCollection(cfg["gee"]["grid_asset"]).map(
        lambda feature: feature.set("region_name", ee.String(feature.get("region_name")).replace("_", " "))
    )
    reducer = ee.Reducer.sum()

    def process_date(date_string: ee.String) -> ee.FeatureCollection:
        same_day = images.filter(ee.Filter.eq("_date", date_string)).sort("_source_id")
        mosaic = same_day.mosaic().unmask(0, False)
        sampled = mosaic.reduceRegions(
            collection=grid,
            reducer=reducer,
            crs=cfg["project"]["crs"],
            scale=20,
            tileScale=4,
        )
        source_ids = same_day.aggregate_array("_source_id")
        earliest = same_day.aggregate_min("_acq_ms")
        latest = same_day.aggregate_max("_acq_ms")
        earliest_generation = same_day.aggregate_min("_generation_ms")
        latest_generation = same_day.aggregate_max("_generation_ms")
        count = same_day.size()

        def annotate(feature: ee.Feature) -> ee.Feature:
            properties = feature.toDictionary()
            # A single-output sum reducer keeps the input band names unchanged.
            area = ee.Number(properties.get("valid_area_m2", 0))
            pixel_count = ee.Number(properties.get("valid_pixel", 0))
            cell_area = ee.Number(feature.get("cell_area_m2"))
            fraction = area.divide(cell_area).max(0).min(1)
            # Zero-filled sum/count bands guarantee reducer keys exist. A zero
            # count means no measurement and is exported as null, not as zero.
            index_keys = ("NDVI", "NDBI", "NDWI")
            index_values = [ee.Number(properties.get(key, 0)).divide(pixel_count.max(1))
                            for key in index_keys]
            indices_present_and_plausible = ee.Number(1)
            for value in index_values:
                indices_present_and_plausible = indices_present_and_plausible.multiply(
                    value.gte(-1.000001).And(value.lte(1.000001))
                )
            return feature.set({
                "observation_date": date_string,
                "earliest_acquisition_ms": earliest,
                "latest_acquisition_ms": latest,
                "source_image_ids": source_ids,
                "granule_count": count,
                "earliest_generation_ms": earliest_generation,
                "latest_generation_ms": latest_generation,
                "NDVI": ee.Algorithms.If(pixel_count.gt(0), index_values[0], None),
                "NDBI": ee.Algorithms.If(pixel_count.gt(0), index_values[1], None),
                "NDWI": ee.Algorithms.If(pixel_count.gt(0), index_values[2], None),
                "valid_fraction": fraction,
                "quality_pass": fraction.gte(cfg["project"]["minimum_valid_fraction"]).And(
                    indices_present_and_plausible.eq(1).And(pixel_count.gt(0))
                ),
            }).select(OUTPUT_COLUMNS)

        return sampled.map(annotate)

    return ee.FeatureCollection(dates.map(process_date)).flatten()


def month_batches(start: str, end_exclusive: str):
    """Yield UTC calendar-month intersections with [start, end_exclusive)."""
    cursor = date.fromisoformat(start)
    end = date.fromisoformat(end_exclusive)
    while cursor < end:
        month_end = date(cursor.year + (cursor.month == 12), cursor.month % 12 + 1, 1)
        yield cursor.isoformat(), min(month_end, end).isoformat()
        cursor = month_end


def pilot_batches(lookback: bool = True):
    cfg = load_config()["project"]
    start = cfg["satellite_lookback_start"] if lookback else cfg["pilot_start"]
    yield from month_batches(start, cfg["pilot_end_exclusive"])
