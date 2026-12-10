"""
Synthetic Dehradun-like dataset  --  NOT REAL DATA.

Purpose: let you run and debug the full pipeline (ML -> DB -> API -> dashboard)
before the Google Earth Engine export is ready. It writes the exact same two files
the GEE export must produce (see README "Data contract"):

    data/zones.geojson   one polygon per zone + elevation_m, slope_deg
    data/readings.csv    one row per zone x year

It builds plausible spatial structure (dense core, forest to the south-east and
north, hills rising to the north-east, a river), urban sprawl over 2019-2025, and
injects a known set of vegetation-clearing events so anomaly detection can be
scored against ground truth. Metrics from this data say NOTHING about real
Dehradun; they only prove the code works.
"""
import json
import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter
from shapely.geometry import box, mapping

from config import DATA_DIR, SEED, YEARS

LST_YEAR_EFFECT = {2019: 0.0, 2020: -0.6, 2021: -0.3, 2022: 1.2, 2023: 0.3, 2024: 1.8, 2025: 0.9}


def _noise(rng, shape, sigma):
    f = gaussian_filter(rng.normal(size=shape), sigma, mode="reflect")
    return (f - f.mean()) / f.std()


def generate(data_dir=DATA_DIR, seed=SEED, nx=40, ny=40, step=0.005,
             lon0=77.95, lat0=30.25, n_events=28):
    rng = np.random.default_rng(seed)
    data_dir.mkdir(parents=True, exist_ok=True)
    shape = (ny, nx)
    lons = lon0 + step * (np.arange(nx) + 0.5)
    lats = lat0 + step * (np.arange(ny) + 0.5)
    LON, LAT = np.meshgrid(lons, lats)

    def blob(lo, la, s):
        return np.exp(-(((LON - lo) ** 2 + (LAT - la) ** 2) / (2 * s ** 2)))

    # ---- terrain: foothills rise to the north-east
    north = np.clip((LAT - 30.30) / 0.15, 0, 1)
    east = np.clip((LON - 77.95) / 0.20, 0, 1)
    elev = 520 + 900 * north ** 1.6 * (0.5 + 0.5 * east) + 35 * _noise(rng, shape, 4)
    gy, gx = np.gradient(elev, step * 110570, step * 111320 * np.cos(np.radians(30.3)))
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))

    # ---- urban structure
    forest = np.clip(1.2 * blob(78.12, 30.27, 0.05) + 0.9 * blob(78.05, 30.44, 0.04), 0, 1)
    U0 = (blob(78.035, 30.320, 0.040) + 0.6 * blob(78.00, 30.30, 0.025)
          + 0.5 * blob(78.08, 30.35, 0.025) + 0.45 * blob(78.02, 30.37, 0.020))
    U0 = np.clip(U0, 0, 1) * (1 - 0.7 * north ** 2) * (1 - 0.9 * forest)
    ring = np.exp(-((U0 - 0.25) / 0.2) ** 2)            # fringe where sprawl happens
    G = np.clip(_noise(rng, shape, 3), 0, None)         # where growth is concentrated
    river_lon = 78.01 + 0.03 * np.sin((LAT - 30.25) * 18)
    water = 0.12 * np.exp(-((LON - river_lon) / 0.004) ** 2)
    open0 = np.clip(0.18 + 0.15 * _noise(rng, shape, 2.5), 0, 0.5) * (1 - U0) * (1 - forest) * (0.5 + ring)

    # ---- injected clearing events (ground truth for anomaly detection)
    veg_2019 = 1 - U0 - open0 - water
    cand = np.argwhere(veg_2019 > 0.45)
    pick = cand[rng.choice(len(cand), size=n_events, replace=False)]
    events = [dict(i=int(i), j=int(j), year=int(rng.choice(YEARS[1:])),
                   frac=float(rng.uniform(0.30, 0.70)), construction=bool(rng.random() < 0.6))
              for i, j in pick]

    rows = []
    year_ndvi_offset = {y: rng.normal(0, 0.02) for y in YEARS}
    for k, year in enumerate(YEARS):
        built = np.clip(U0 + 0.025 * k * G * (0.4 + ring) + 0.01 * _noise(rng, shape, 1.2), 0, 0.95)
        open_l = np.clip(open0 - 0.6 * (built - U0) + 0.01 * _noise(rng, shape, 1.2), 0, 0.6)
        open_l = np.clip(np.minimum(open_l, 0.99 - built - water), 0, None)
        veg = np.clip(1 - built - open_l - water, 0.01, 1)
        for e in events:
            if year >= e["year"]:
                loss = e["frac"] * veg[e["i"], e["j"]]
                veg[e["i"], e["j"]] -= loss
                if e["construction"]:
                    built[e["i"], e["j"]] += 0.8 * loss
                    open_l[e["i"], e["j"]] += 0.2 * loss
                else:
                    open_l[e["i"], e["j"]] += loss

        valid = np.clip(rng.normal(90, 8, shape) - 12 * np.clip(_noise(rng, shape, 6), 0, None), 30, 100)
        ndvi_noise = rng.normal(0, 1, shape) * (0.02 + 0.08 * (1 - valid / 100))
        ndvi = np.clip(0.10 + 0.72 * veg + year_ndvi_offset[year] + ndvi_noise, -0.1, 0.95)
        ndvi_std = np.clip(0.04 + 0.15 * np.sqrt(veg * (1 - veg)) + rng.normal(0, 0.01, shape), 0.01, 0.4)

        road = np.clip(0.4 + 14 * built * rng.uniform(0.7, 1.3, shape), 0, None)
        pop = 100 + 18000 * built ** 1.3 * rng.lognormal(0, 0.4, shape)

        lst = (30.0 * veg + 43.0 * built + 40.0 * open_l + 28.0 * water
               + 2.5 * built ** 2 - 0.0065 * (elev - 550) + 0.05 * road + 0.00006 * pop
               + LST_YEAR_EFFECT[year] + 1.8 * _noise(rng, shape, 5) + 0.8 * _noise(rng, shape, 1.5))
        lst = 0.7 * lst + 0.3 * gaussian_filter(lst, 1.2)          # heat spills into neighbours
        lst += rng.normal(0, 0.9, shape) + rng.normal(0, 1, shape) * 1.0 * (1 - valid / 100)

        for i in range(ny):
            for j in range(nx):
                rows.append((f"Z{i * nx + j:04d}", year, ndvi[i, j], ndvi_std[i, j], lst[i, j],
                             100 * veg[i, j], 100 * built[i, j], 100 * open_l[i, j], 100 * water[i, j],
                             road[i, j], pop[i, j], valid[i, j]))

    cols = ["zone_code", "year", "ndvi_mean", "ndvi_std", "lst_mean_c", "veg_pct", "built_up_pct",
            "open_land_pct", "water_pct", "road_density_km_km2", "pop_density_per_km2", "valid_pixel_pct"]
    readings = pd.DataFrame(rows, columns=cols).round(4)
    readings.to_csv(data_dir / "readings.csv", index=False)

    feats = []
    for i in range(ny):
        for j in range(nx):
            feats.append({
                "type": "Feature",
                "properties": {"zone_code": f"Z{i * nx + j:04d}", "ward_name": None,
                               "elevation_m": round(float(elev[i, j]), 1),
                               "slope_deg": round(float(slope[i, j]), 2)},
                "geometry": mapping(box(lon0 + j * step, lat0 + i * step,
                                        lon0 + (j + 1) * step, lat0 + (i + 1) * step)),
            })
    (data_dir / "zones.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}))

    truth = pd.DataFrame([{"zone_code": f"Z{e['i'] * nx + e['j']:04d}", "year": e["year"],
                           "veg_loss_frac": round(e["frac"], 3), "construction": e["construction"]}
                          for e in events])
    truth.to_csv(data_dir / "_synthetic_truth_anomalies.csv", index=False)
    print(f"[synthetic] {len(feats)} zones x {len(YEARS)} years = {len(readings)} rows; "
          f"{len(events)} injected clearing events -> {data_dir}")


if __name__ == "__main__":
    generate()
