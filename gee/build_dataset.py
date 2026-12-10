#!/usr/bin/env python3
"""
Merge Earth Engine output + OpenStreetMap roads into the file the ML pipeline reads: data/readings.csv

    python gee/build_dataset.py            # needs data/readings_gee.csv and data/roads.csv
    python gee/build_dataset.py --no-roads # no OSM available: road density filled with 0 (feature becomes useless)

Then:  cd ml && python run_pipeline.py     (no --synthetic)
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
FINAL = ["zone_code", "year", "ndvi_mean", "ndvi_std", "lst_mean_c", "veg_pct", "built_up_pct", "open_land_pct",
         "water_pct", "road_density_km_km2", "pop_density_per_km2", "valid_pixel_pct"]


def build(data_dir, no_roads=False):
    gee = pd.read_csv(data_dir / "readings_gee.csv")
    if no_roads:
        print("WARNING: road density set to 0 for every zone; the model cannot learn from it.")
        gee["road_density_km_km2"] = 0.0
    else:
        roads = data_dir / "roads.csv"
        if not roads.exists():
            sys.exit("data/roads.csv not found. Run  python gee/osm_roads.py  (or use --no-roads).")
        gee = gee.merge(pd.read_csv(roads), on="zone_code", how="left")
        miss = gee["road_density_km_km2"].isna().mean()
        if miss:
            print(f"  {miss:.1%} of rows had no road value; filled with 0")
            gee["road_density_km_km2"] = gee["road_density_km_km2"].fillna(0.0)
    # pipeline needs these to be present and numeric; rows with no NDVI are useless
    before = len(gee)
    gee = gee.dropna(subset=["ndvi_mean", "veg_pct", "built_up_pct"]).reset_index(drop=True)
    for c in ("pop_density_per_km2", "valid_pixel_pct"):
        gee[c] = gee[c].fillna(gee[c].median())
    out = gee[FINAL]
    out.to_csv(data_dir / "readings.csv", index=False)
    print(f"Saved data/readings.csv: {len(out)} rows ({before - len(out)} dropped for missing NDVI/land cover), "
          f"{out.zone_code.nunique()} zones, years {out.year.min()}-{out.year.max()}, "
          f"LST missing in {out.lst_mean_c.isna().mean():.1%} of rows")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-roads", action="store_true")
    build(DATA_DIR, ap.parse_args().no_roads)
