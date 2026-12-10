"""
Offline tests for the download scripts (no Earth Engine account needed).
It fakes Earth Engine's replies, then checks grid layout, caching/resume, parsing, the roads maths, the merge,
and that the resulting files pass the ML pipeline's own validation.   Run:  python gee/test_offline.py
"""
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "ml"))
import build_dataset as bd  # noqa: E402
import gee_export as gx  # noqa: E402
import osm_roads as osm  # noqa: E402


class FakeEE:                                   # just enough for collect() to run
    class Geometry:
        @staticmethod
        def Rectangle(*a, **k):
            return None


def fake_reduce(kind, image, chunk):
    """Mimics the property names Earth Engine returns for reduceRegions."""
    rng = np.random.default_rng(len(chunk))
    out = []
    for z in chunk:
        urban = np.exp(-((z["lon"] - 78.04) ** 2 + (z["lat"] - 30.32) ** 2) / 0.002)
        if kind == "A":
            out.append({"zone_code": z["zone_code"], "ndvi_mean": 0.6 - 0.35 * urban + rng.normal(0, .02),
                        "ndvi_stdDev": 0.1, "s2_valid_mean": 0.95, "s2_valid_stdDev": 0.2,
                        "veg_pct_mean": 0.7 - 0.5 * urban, "built_up_pct_mean": 0.1 + 0.6 * urban,
                        "open_land_pct_mean": 0.1, "water_pct_mean": 0.02})
        elif kind == "B":
            out.append({"zone_code": z["zone_code"], "lst_mean": 32 + 9 * urban + rng.normal(0, .5),
                        "lst_stdDev": 1, "lst_valid_mean": 0.9 if z["lat"] < 30.44 else 0.1, "lst_valid_stdDev": .3})
        elif kind == "P":
            out.append({"zone_code": z["zone_code"], "sum": 3000 * urban + 20})      # single band -> 'sum'
        else:
            out.append({"zone_code": z["zone_code"], "elevation_mean": 600 + 900 * (z["lat"] - 30.25) / 0.2,
                        "elevation_stdDev": 5, "slope_mean": 3.0, "slope_stdDev": 1})
    return out


def main():
    # 1. grid
    zones = gx.make_grid(gx.DEFAULT_BBOX, gx.CELL_DEG)
    assert len(zones) == 1600 and zones[0]["zone_code"] == "Z0000" and zones[-1]["zone_code"] == "Z1599"
    print("ok  grid: 1600 zones, row-major codes")

    # 2. collect + assemble with faked Earth Engine, incl. cache/resume
    gx.ee = FakeEE
    gx.build_image_A = gx.build_image_B = lambda y, r: None
    gx.build_image_P = lambda y, r: None
    gx.build_image_S = lambda: None
    calls = {"n": 0}

    def counting(kind, image, chunk):
        calls["n"] += 1
        return fake_reduce(kind, image, chunk)

    gx.reduce_chunk = counting
    years = [2019, 2020, 2021, 2022]
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        res, nch = gx.collect(zones, years, 200, 2, td / "cache")
        first = calls["n"]
        res2, _ = gx.collect(zones, years, 200, 2, td / "cache")
        assert calls["n"] == first, "second run should be served entirely from cache"
        print(f"ok  collect: {first} requests, rerun made 0 (resume works)")
        readings, zones_out = gx.assemble(res, nch, zones, years)
        assert len(readings) == 1600 * 4 and readings.zone_code.nunique() == 1600
        assert readings.loc[readings.zone_code == "Z0800", "pop_density_per_km2"].notna().all()
        assert readings["lst_mean_c"].isna().any() and readings["valid_pixel_pct"].notna().all()
        assert zones_out.elevation_m.notna().all()
        sums = readings[["veg_pct", "built_up_pct", "open_land_pct", "water_pct"]].sum(axis=1)
        print(f"ok  assemble: {len(readings)} rows; LST blanked where Landsat coverage < {gx.MIN_LST_VALID_PCT}% "
              f"({readings.lst_mean_c.isna().mean():.1%} of rows); land-cover sums {sums.min():.0f}-{sums.max():.0f}")
        gx.sanity_report(readings)

        # 3. write files like the real script does
        gx.write_zones_geojson(zones, zones_out, td / "zones.geojson")
        readings.to_csv(td / "readings_gee.csv", index=False)

        # 4. roads maths on a hand-made case: a 1 km road through zone Z0000 (0.005 deg ~ 0.55 km) ...
        import geopandas as gpd
        from shapely.geometry import LineString
        zg = gpd.read_file(td / "zones.geojson")
        x0, y0, x1, y1 = zones[0]["x0"], zones[0]["y0"], zones[0]["x1"], zones[0]["y1"]
        roads = gpd.GeoDataFrame(geometry=[LineString([(x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2)])], crs=4326)
        dens = osm.density_from_roads(roads, zg).set_index("zone_code")["road_density_km_km2"]
        expect = (x1 - x0) * 111.32 * np.cos(np.radians(30.2525)) / gx.zone_area_km2(zones[0])
        assert abs(dens["Z0000"] - expect) / expect < 0.02 and dens.drop("Z0000").sum() == 0
        print(f"ok  roads: {dens['Z0000']:.2f} km/km2 in the crossed zone (expected {expect:.2f}), 0 elsewhere")
        dens.reset_index().to_csv(td / "roads.csv", index=False)

        # 5. merge + the ML pipeline's own validation
        final = bd.build(td, no_roads=False)
        import features as F
        import config as C
        C.DATA_DIR = td
        z, r, _ = F.load_inputs(td)                      # runs F.validate(): raises on contract violations
        df = F.build_features(r, z)
        print(f"ok  contract: ML pipeline loaded the files; {len(df)} rows, "
              f"{int(df.has_history.sum())} with history, {int(df.usable.sum())} usable for training")
    print("\nALL OFFLINE TESTS PASSED (Earth Engine itself still needs your --test run)")


if __name__ == "__main__":
    main()
