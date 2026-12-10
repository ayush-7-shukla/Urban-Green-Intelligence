#!/usr/bin/env python3
"""
Download real satellite data for the study area from Google Earth Engine.

Produces (in ../data/):
    zones.geojson       one polygon per grid zone + elevation_m + slope_deg
    readings_gee.csv    one row per zone x year (NDVI, LST, land-cover shares, population, quality)

Road density is NOT in Earth Engine; run osm_roads.py and build_dataset.py afterwards.

HOW TO RUN
    pip install earthengine-api pandas numpy shapely
    earthengine authenticate                                  # once, opens a browser
    python gee/gee_export.py --project YOUR_PROJECT_ID --test # 20 zones, 1 year: check it works FIRST
    python gee/gee_export.py --project YOUR_PROJECT_ID        # full run (safe to stop and re-run: it resumes)

YOUR_PROJECT_ID is the Google Cloud project that is registered for Earth Engine
(e.g. "my-project-123"), not your e-mail address.

WHAT IT COMPUTES (per zone, per year, one fixed season so years are comparable)
    ndvi_mean, ndvi_std   Sentinel-2 SR (harmonized), clear pixels only (SCL mask), median composite
    lst_mean_c            Landsat 8 + 9 Collection 2 Level-2 surface temperature, clear pixels, median composite
    veg/built/open/water  Dynamic World label shares (season mode) in %
    pop_density_per_km2   WorldPop 100 m (Earth Engine only has it up to 2020; later years reuse 2020)
    valid_pixel_pct       the WORSE of Sentinel-2 and Landsat clear-pixel coverage
    elevation_m, slope_deg  SRTM 30 m

THINGS TO KNOW
    * Landsat passes at ~10:30 local time: this is MORNING surface temperature, not the afternoon peak.
    * The "season" (default April 1 - June 30, pre-monsoon, hottest and mostly clear) is set in SEASON below.
    * Dust and haze in pre-monsoon can slip through cloud masks; valid_pixel_pct and the ML quality filter help.
    * Not yet verified end to end against a live Earth Engine account by the author: run --test first.
"""
import argparse
import hashlib
import json
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
from shapely.geometry import box, mapping, shape

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

# ============================================================ settings you may edit
DEFAULT_BBOX = (77.95, 30.25, 78.15, 30.45)   # lon_min, lat_min, lon_max, lat_max  (Dehradun + surroundings)
CELL_DEG = 0.005                              # ~500 m zones. Smaller = more zones = slower
YEARS = list(range(2019, 2026))
SEASON_START = (4, 1)                         # April 1
SEASON_END_EXCLUSIVE = (7, 1)                 # up to (not including) July 1
S2_MAX_CLOUDY_PCT = 60                        # drop Sentinel-2 scenes cloudier than this
LANDSAT_MAX_CLOUD = 60                        # drop Landsat scenes cloudier than this
MIN_LST_VALID_PCT = 20                        # zones with less clear Landsat coverage get LST = missing
POP_LAST_YEAR = 2020                          # last year WorldPop has in Earth Engine
# Dynamic World class ids: 0 water, 1 trees, 2 grass, 3 flooded veg, 4 crops, 5 shrub, 6 built, 7 bare, 8 snow
DW_GROUPS = {"veg_pct": [1, 2, 3, 4, 5], "built_up_pct": [6], "open_land_pct": [7], "water_pct": [0]}
TEST_CENTER = (78.0412, 30.3243)              # central Dehradun, used by --test
# =====================================================================================

ee = None  # set by init_ee()


# ------------------------------------------------------------------ grid
def make_grid(bbox, step, boundary_path=None):
    """Row-major grid of square zones: zone_code Z0000, Z0001, ... (same scheme as the synthetic data)."""
    x0, y0, x1, y1 = bbox
    nx, ny = round((x1 - x0) / step), round((y1 - y0) / step)
    boundary = None
    if boundary_path:
        gj = json.loads(Path(boundary_path).read_text())
        geoms = [shape(f["geometry"]) for f in gj["features"]] if gj.get("type") == "FeatureCollection" else [shape(gj)]
        from shapely.ops import unary_union
        boundary = unary_union(geoms)
    zones = []
    for i in range(ny):
        for j in range(nx):
            g = box(x0 + j * step, y0 + i * step, x0 + (j + 1) * step, y0 + (i + 1) * step)
            if boundary is not None and not g.intersects(boundary):
                continue
            c = g.centroid
            zones.append({"zone_code": f"Z{i * nx + j:04d}", "geom": g, "x0": g.bounds[0], "y0": g.bounds[1],
                          "x1": g.bounds[2], "y1": g.bounds[3], "lon": c.x, "lat": c.y})
    return zones


def km_between(lon1, lat1, lon2, lat2):
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))


def zone_area_km2(z):
    return (z["x1"] - z["x0"]) * 111.32 * math.cos(math.radians(z["lat"])) * (z["y1"] - z["y0"]) * 110.57


# ------------------------------------------------------------------ Earth Engine images
def init_ee(project):
    global ee
    import ee as _ee
    try:
        _ee.Initialize(project=project)
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Could not start Earth Engine: {str(e)[:300]}\n"
                 "  1) run once:  earthengine authenticate\n"
                 "  2) check that --project is the Google Cloud project ID registered for Earth Engine")
    ee = _ee


def season_dates(year):
    return (f"{year}-{SEASON_START[0]:02d}-{SEASON_START[1]:02d}",
            f"{year}-{SEASON_END_EXCLUSIVE[0]:02d}-{SEASON_END_EXCLUSIVE[1]:02d}")


def build_image_A(year, region):
    """10 m bands: NDVI, Sentinel-2 clear-pixel flag, land-cover class indicators (1/0)."""
    start, end = season_dates(year)
    s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(region).filterDate(start, end)
          .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", S2_MAX_CLOUDY_PCT)))

    def prep(img):
        scl = img.select("SCL")                       # keep: dark, vegetation, bare, water, unclassified
        ok = scl.eq(2).Or(scl.eq(4)).Or(scl.eq(5)).Or(scl.eq(6)).Or(scl.eq(7))
        return img.normalizedDifference(["B8", "B4"]).rename("ndvi").updateMask(ok)

    ndvi = s2.map(prep).median()
    s2_valid = ndvi.mask().rename("s2_valid")         # 1 where at least one clear observation exists

    dw = (ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1").filterBounds(region).filterDate(start, end)
          .select("label").mode())
    lc = []
    for name, ids in DW_GROUPS.items():
        m = dw.eq(ids[0])
        for i in ids[1:]:
            m = m.Or(dw.eq(i))
        lc.append(m.rename(name))
    return ee.Image.cat([ndvi, s2_valid] + lc)


def build_image_B(year, region):
    """30 m bands: land surface temperature (deg C) and Landsat clear-pixel flag."""
    start, end = season_dates(year)

    def prep(img):
        st = img.select("ST_B10")
        lst = st.multiply(0.00341802).add(149.0).subtract(273.15)      # Kelvin -> Celsius (USGS C2 L2 scaling)
        clear = img.select("QA_PIXEL").bitwiseAnd(63).eq(0)            # no fill/dilated cloud/cirrus/cloud/shadow/snow
        ok = clear.And(st.gt(0)).And(lst.gt(5)).And(lst.lt(75))
        return lst.rename("lst").updateMask(ok)

    cols = [ee.ImageCollection(c).filterBounds(region).filterDate(start, end)
            .filter(ee.Filter.lt("CLOUD_COVER", LANDSAT_MAX_CLOUD))
            for c in ("LANDSAT/LC08/C02/T1_L2", "LANDSAT/LC09/C02/T1_L2")]
    lst = cols[0].merge(cols[1]).map(prep).median()
    return ee.Image.cat([lst, lst.mask().rename("lst_valid")])


def build_image_P(pop_year, region):
    pop = (ee.ImageCollection("WorldPop/GP/100m/pop").filterDate(f"{pop_year}-01-01", f"{pop_year + 1}-01-01")
           .filterBounds(region).mosaic())
    return pop.select("population")


def build_image_S():
    srtm = ee.Image("USGS/SRTMGL1_003")
    return ee.Image.cat([srtm.select("elevation"), ee.Terrain.slope(srtm).rename("slope")])


def zones_to_fc(chunk):
    feats = [ee.Feature(ee.Geometry.Rectangle([z["x0"], z["y0"], z["x1"], z["y1"]], "EPSG:4326", False),
                        {"zone_code": z["zone_code"]}) for z in chunk]
    return ee.FeatureCollection(feats)


def reduce_chunk(kind, image, chunk):
    """Server-side zonal statistics for one chunk of zones; returns a list of property dicts."""
    if kind == "P":
        reducer, scale = ee.Reducer.sum(), 100
    else:
        reducer = ee.Reducer.mean().combine(ee.Reducer.stdDev(), "", True)
        scale = {"A": 10, "B": 30, "S": 30}[kind]
    out = image.reduceRegions(collection=zones_to_fc(chunk), reducer=reducer, scale=scale, tileScale=4).getInfo()
    return [f["properties"] for f in out["features"]]


def with_retry(fn, tries=4):
    for k in range(tries):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            if k == tries - 1:
                raise
            wait = 5 * 2 ** k
            print(f"    retry in {wait}s after: {str(e)[:120]}", flush=True)
            time.sleep(wait)


# ------------------------------------------------------------------ orchestration
def settings_hash(bbox, step, years):
    blob = json.dumps([bbox, step, SEASON_START, SEASON_END_EXCLUSIVE, S2_MAX_CLOUDY_PCT, LANDSAT_MAX_CLOUD,
                       DW_GROUPS, sorted(years)])
    return hashlib.md5(blob.encode()).hexdigest()[:8]


def collect(zones, years, chunk_size, workers, cache_dir):
    """Run every (kind, year, chunk) job, caching each result so a stopped run can resume."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    region = ee.Geometry.Rectangle([min(z["x0"] for z in zones), min(z["y0"] for z in zones),
                                    max(z["x1"] for z in zones), max(z["y1"] for z in zones)], "EPSG:4326", False)
    chunks = [zones[i:i + chunk_size] for i in range(0, len(zones), chunk_size)]
    plan = [("S", 0)]
    plan += [(k, y) for y in years for k in ("A", "B")]
    plan += [("P", y) for y in sorted({min(y, POP_LAST_YEAR) for y in years})]
    images = {}
    for kind, y in plan:
        images[(kind, y)] = {"A": lambda: build_image_A(y, region), "B": lambda: build_image_B(y, region),
                             "P": lambda: build_image_P(y, region), "S": build_image_S}[kind]()

    jobs, results = [], {}
    for kind, y in plan:
        for ci, chunk in enumerate(chunks):
            f = cache_dir / f"{kind}_{y}_{ci:03d}.json"
            if f.exists():
                results[(kind, y, ci)] = json.loads(f.read_text())
            else:
                jobs.append((kind, y, ci, chunk, f))
    print(f"  {len(plan) * len(chunks)} jobs, {len(results)} already cached, {len(jobs)} to run "
          f"({len(zones)} zones in {len(chunks)} chunks, {workers} parallel)", flush=True)

    def run(job):
        kind, y, ci, chunk, f = job
        props = with_retry(lambda: reduce_chunk(kind, images[(kind, y)], chunk))
        f.write_text(json.dumps(props))
        return (kind, y, ci), props

    done = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(run, j) for j in jobs]
        for fu in as_completed(futs):
            key, props = fu.result()
            results[key] = props
            done += 1
            if done % 5 == 0 or done == len(jobs):
                print(f"  ... {done}/{len(jobs)} jobs done", flush=True)
    return results, len(chunks)


def _get(props, band, stat, single=False):
    """Earth Engine names output properties '<band>_<stat>' for multi-band images but just '<stat>' for a
    single band; accept either, so a naming difference does not silently produce empty columns."""
    for key in (f"{band}_{stat}", stat if single else None, band if single else None):
        if key and key in props and props[key] is not None:
            return props[key]
    return np.nan


def assemble(results, n_chunks, zones, years):
    def props_of(kind, y):
        out = []
        for ci in range(n_chunks):
            out += results[(kind, y, ci)]
        return {p["zone_code"]: p for p in out}

    static = props_of("S", 0)
    area = {z["zone_code"]: zone_area_km2(z) for z in zones}
    rows = []
    for y in years:
        A, B, P = props_of("A", y), props_of("B", y), props_of("P", min(y, POP_LAST_YEAR))
        for z in zones:
            c = z["zone_code"]
            a, b, p = A.get(c, {}), B.get(c, {}), P.get(c, {})
            s2_valid = 100 * _get(a, "s2_valid", "mean")
            lst_valid = 100 * _get(b, "lst_valid", "mean")
            lst = _get(b, "lst", "mean")
            rows.append({
                "zone_code": c, "year": y,
                "ndvi_mean": _get(a, "ndvi", "mean"), "ndvi_std": _get(a, "ndvi", "stdDev"),
                "lst_mean_c": lst if (lst_valid >= MIN_LST_VALID_PCT) else np.nan,
                **{k: 100 * _get(a, k, "mean") for k in DW_GROUPS},
                "pop_density_per_km2": _get(p, "population", "sum", single=True) / area[c],
                "valid_pixel_pct": np.nanmin([s2_valid, lst_valid]) if not (np.isnan(s2_valid) and np.isnan(lst_valid)) else np.nan,
                "s2_valid_pct": s2_valid, "lst_valid_pct": lst_valid,
            })
    readings = pd.DataFrame(rows).round(4)
    zones_out = pd.DataFrame([{"zone_code": z["zone_code"],
                               "elevation_m": _get(static.get(z["zone_code"], {}), "elevation", "mean"),
                               "slope_deg": _get(static.get(z["zone_code"], {}), "slope", "mean")} for z in zones]).round(2)
    return readings, zones_out


def write_zones_geojson(zones, zones_out, path):
    st = zones_out.set_index("zone_code")
    feats = []
    for z in zones:
        r = st.loc[z["zone_code"]]
        feats.append({"type": "Feature",
                      "properties": {"zone_code": z["zone_code"], "ward_name": None,
                                     "elevation_m": None if pd.isna(r.elevation_m) else float(r.elevation_m),
                                     "slope_deg": None if pd.isna(r.slope_deg) else float(r.slope_deg)},
                      "geometry": mapping(z["geom"])})
    path.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))


def sanity_report(readings):
    print("\nSANITY CHECK (what to look for in Dehradun, pre-monsoon):")
    g = readings.groupby("year").agg(ndvi=("ndvi_mean", "mean"), lst=("lst_mean_c", "mean"),
                                     veg=("veg_pct", "mean"), built=("built_up_pct", "mean"),
                                     lst_missing=("lst_mean_c", lambda s: s.isna().mean()),
                                     ndvi_missing=("ndvi_mean", lambda s: s.isna().mean()))
    print(g.round(3).to_string())
    problems = []
    if readings["ndvi_mean"].dropna().between(-1, 1).mean() < 1:
        problems.append("NDVI outside [-1, 1]")
    if (readings["lst_mean_c"].dropna() > 65).any() or (readings["lst_mean_c"].dropna() < 10).any():
        problems.append("LST outside 10-65 C: check the Kelvin->Celsius step")
    s = readings[["veg_pct", "built_up_pct", "open_land_pct", "water_pct"]].sum(axis=1).dropna()
    if len(s) and not s.between(90, 101).mean() > 0.9:
        problems.append("land-cover shares do not sum to ~100%")
    for y, m in g["lst_missing"].items():
        if m > 0.3:
            problems.append(f"{y}: {m:.0%} of zones have no usable LST (too cloudy? widen the season)")
    for y, m in g["ndvi_missing"].items():
        if m > 0.1:
            problems.append(f"{y}: {m:.0%} of zones have no NDVI")
    print("\n" + ("PROBLEMS:\n  - " + "\n  - ".join(problems) if problems else "No obvious problems."))
    return problems


def parse_years(s):
    if "-" in s:
        a, b = s.split("-")
        return list(range(int(a), int(b) + 1))
    return [int(v) for v in s.split(",")]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", help="Google Cloud project ID registered for Earth Engine")
    ap.add_argument("--test", action="store_true", help="tiny run: ~20 central zones, one year, prints results")
    ap.add_argument("--years", default=f"{YEARS[0]}-{YEARS[-1]}", help="e.g. 2019-2025 or 2022,2024")
    ap.add_argument("--bbox", nargs=4, type=float, metavar=("LON_MIN", "LAT_MIN", "LON_MAX", "LAT_MAX"),
                    default=DEFAULT_BBOX)
    ap.add_argument("--boundary", help="optional GeoJSON of the city boundary; keeps only zones that touch it")
    ap.add_argument("--cell", type=float, default=CELL_DEG, help="zone size in degrees (0.005 ~ 500 m)")
    ap.add_argument("--chunk", type=int, default=200, help="zones per request; lower it if you get timeouts")
    ap.add_argument("--workers", type=int, default=4, help="parallel requests")
    args = ap.parse_args()

    years = parse_years(args.years)
    zones = make_grid(tuple(args.bbox), args.cell, args.boundary)
    if args.test:
        years = years[-1:] if args.years == f"{YEARS[0]}-{YEARS[-1]}" else years
        zones = [z for z in zones if km_between(z["lon"], z["lat"], *TEST_CENTER) <= 1.2][:20]
    print(f"{len(zones)} zones, years {years[0]}-{years[-1]}, season {season_dates(years[0])}")
    if not zones:
        sys.exit("No zones: check --bbox / --boundary")

    init_ee(args.project)
    cache_dir = DATA_DIR / ("_gee_cache_test" if args.test else "_gee_cache") / settings_hash(tuple(args.bbox), args.cell, years)
    t0 = time.time()
    results, n_chunks = collect(zones, years, args.chunk if not args.test else 50, args.workers, cache_dir)
    readings, zones_out = assemble(results, n_chunks, zones, years)
    problems = sanity_report(readings)

    if args.test:
        print("\nFirst rows:")
        print(readings.head(8).to_string(index=False))
        print(f"\n--test finished in {time.time() - t0:.0f}s. Nothing was saved. If the numbers above look right, "
              f"run again without --test.")
        return
    DATA_DIR.mkdir(exist_ok=True)
    write_zones_geojson(zones, zones_out, DATA_DIR / "zones.geojson")
    readings.to_csv(DATA_DIR / "readings_gee.csv", index=False)
    print(f"\nSaved {DATA_DIR / 'zones.geojson'} and {DATA_DIR / 'readings_gee.csv'} "
          f"in {(time.time() - t0) / 60:.1f} min."
          + ("  (see PROBLEMS above)" if problems else ""))
    print("Next: python gee/osm_roads.py   then   python gee/build_dataset.py")


if __name__ == "__main__":
    main()
