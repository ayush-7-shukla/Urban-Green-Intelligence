"""
Load pipeline results into MySQL 8.

    1) In MySQL Workbench, run database/schema_mysql.sql (creates the urban_green database)
    2) python run_pipeline.py                      # produces ../outputs/*.csv
    3) set DATABASE_URL, then:  python load_to_db.py

    PowerShell:  $env:DATABASE_URL = "mysql://root:YourPassword@localhost:3306/urban_green"
    (if the password contains @ or : write them as %40 and %3A)

Safe to re-run: zones/readings/changes/recommendations are updated in place; every run adds a NEW row to model_runs
and makes it the active one. Anomaly review fields (status, reviewer_notes) are never overwritten.
Everything happens in ONE transaction: either all tables load or none do.
"""
import argparse
import json
import math
import os
from datetime import date
from urllib.parse import unquote, urlparse

import numpy as np
import pandas as pd
import pymysql
from shapely.geometry import shape

import config as C
import features as F

BATCH = 2000


def clean(df, cols):
    """DataFrame -> list of tuples PyMySQL can send (NaN/NA -> NULL, numpy scalars -> Python)."""
    out = []
    for row in df[cols].itertuples(index=False, name=None):
        out.append(tuple(None if pd.isna(v) else (v.item() if isinstance(v, np.generic) else v) for v in row))
    return out


def jdump(obj):
    """JSON text for a MySQL JSON column. NaN/Infinity are not valid JSON, so they become null."""
    def fix(o):
        if isinstance(o, dict):
            return {k: fix(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [fix(v) for v in o]
        if isinstance(o, np.generic):
            o = o.item()
        return None if isinstance(o, float) and not math.isfinite(o) else o
    return json.dumps(fix(obj))


def many(cur, sql, rows):
    for i in range(0, len(rows), BATCH):
        cur.executemany(sql, rows[i:i + BATCH])


def connect(dsn):
    u = urlparse(dsn)
    if not u.scheme.startswith("mysql"):
        raise SystemExit("DATABASE_URL must start with mysql://  (example: mysql://root:password@localhost:3306/urban_green)")
    return pymysql.connect(host=u.hostname or "localhost", port=u.port or 3306, user=unquote(u.username or ""),
                           password=unquote(u.password or ""), database=(u.path or "/urban_green").lstrip("/"),
                           charset="utf8mb4", autocommit=False)


def load(dsn):
    out = C.OUT_DIR
    zones, readings, gj = F.load_inputs()
    enriched = pd.read_csv(out / "readings_enriched.csv")
    metrics = json.loads((out / "metrics.json").read_text())
    con = connect(dsn)
    try:
        with con.cursor() as cur:
            # ---- city (bounding box + centre from the zones)
            minx, miny, maxx, maxy = (min(shape(f["geometry"]).bounds[0] for f in gj["features"]),
                                      min(shape(f["geometry"]).bounds[1] for f in gj["features"]),
                                      max(shape(f["geometry"]).bounds[2] for f in gj["features"]),
                                      max(shape(f["geometry"]).bounds[3] for f in gj["features"]))
            cur.execute("""INSERT INTO cities (name, state, country, min_lon, min_lat, max_lon, max_lat, lon, lat)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON DUPLICATE KEY UPDATE country=VALUES(country), min_lon=VALUES(min_lon), min_lat=VALUES(min_lat),
                             max_lon=VALUES(max_lon), max_lat=VALUES(max_lat), lon=VALUES(lon), lat=VALUES(lat),
                             city_id=LAST_INSERT_ID(city_id)""",
                        (C.CITY["name"], C.CITY["state"], C.CITY["country"], minx, miny, maxx, maxy,
                         (minx + maxx) / 2, (miny + maxy) / 2))
            city_id = cur.lastrowid

            # ---- zones (shape stored as GeoJSON text + bounding box + centre; area is approximate, within ~1%)
            area = zones.set_index("zone_code")["area_km2"].to_dict()
            rows = []
            for f in gj["features"]:
                p, b, c = f["properties"], shape(f["geometry"]).bounds, shape(f["geometry"]).centroid
                rows.append((city_id, p["zone_code"], p.get("ward_name"), json.dumps(f["geometry"]), b[0], b[1], b[2], b[3],
                             c.x, c.y, area[p["zone_code"]], p.get("elevation_m"), p.get("slope_deg")))
            many(cur, """INSERT INTO zones (city_id, zone_code, ward_name, geometry_json, min_lon, min_lat, max_lon, max_lat,
                                            lon, lat, area_km2, elevation_m, slope_deg)
                         VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                         ON DUPLICATE KEY UPDATE ward_name=VALUES(ward_name), geometry_json=VALUES(geometry_json),
                           min_lon=VALUES(min_lon), min_lat=VALUES(min_lat), max_lon=VALUES(max_lon), max_lat=VALUES(max_lat),
                           lon=VALUES(lon), lat=VALUES(lat), area_km2=VALUES(area_km2),
                           elevation_m=VALUES(elevation_m), slope_deg=VALUES(slope_deg)""", rows)
            cur.execute("SELECT zone_code, zone_id FROM zones WHERE city_id=%s", (city_id,))
            zid = dict(cur.fetchall())

            # ---- periods (data/periods.csv: year,start_date,end_date -- else assume Apr-Jun composites)
            pfile = C.DATA_DIR / "periods.csv"
            if pfile.exists():
                per = pd.read_csv(pfile)
            else:
                yrs = sorted(int(y) for y in readings["year"].unique())
                per = pd.DataFrame({"year": yrs, "start_date": [date(y, 4, 1) for y in yrs],
                                    "end_date": [date(y, 6, 30) for y in yrs]})
            for r in per.itertuples():
                cur.execute("""INSERT INTO periods (label, kind, year, start_date, end_date) VALUES (%s,'annual',%s,%s,%s)
                               ON DUPLICATE KEY UPDATE start_date=VALUES(start_date), end_date=VALUES(end_date),
                                 period_id=LAST_INSERT_ID(period_id)""", (str(r.year), int(r.year), r.start_date, r.end_date))
            cur.execute("SELECT year, period_id FROM periods WHERE kind='annual'")
            pid = {int(y): i for y, i in cur.fetchall()}

            # ---- readings
            rd = readings.merge(enriched, on=["zone_code", "year"], how="left")
            rd["zone_id"], rd["period_id"] = rd["zone_code"].map(zid), rd["year"].map(pid)
            cols = ["zone_id", "period_id", "ndvi_mean", "ndvi_std", "lst_mean_c", "veg_pct", "built_up_pct", "open_land_pct",
                    "water_pct", "road_density_km_km2", "pop_density_per_km2", "valid_pixel_pct", "lst_percentile", "observed_risk"]
            upd = ", ".join(f"{c}=VALUES({c})" for c in cols[2:])
            many(cur, f"INSERT INTO environmental_readings ({', '.join(cols)}) VALUES ({','.join(['%s'] * len(cols))}) "
                      f"ON DUPLICATE KEY UPDATE {upd}", clean(rd, cols))

            # ---- change detection
            ch = pd.read_csv(out / "changes.csv")
            ch["zone_id"], ch["pf"], ch["pt"] = ch["zone_code"].map(zid), ch["year_from"].map(pid), ch["year_to"].map(pid)
            for b in ("reliable", "is_significant"):
                ch[b] = ch[b].astype(int)
            ccols = ["zone_id", "pf", "pt", "ndvi_from", "ndvi_to", "ndvi_change", "ndvi_change_adj", "robust_z",
                     "lst_change_adj_c", "built_up_change_pct", "change_class", "reliable", "is_significant"]
            many(cur, """INSERT INTO change_detection (zone_id, period_from, period_to, ndvi_from, ndvi_to, ndvi_change,
                           ndvi_change_adj, robust_z, lst_change_adj_c, built_up_change_pct, change_class, reliable, is_significant)
                         VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                         ON DUPLICATE KEY UPDATE ndvi_change=VALUES(ndvi_change), ndvi_change_adj=VALUES(ndvi_change_adj),
                           robust_z=VALUES(robust_z), lst_change_adj_c=VALUES(lst_change_adj_c),
                           built_up_change_pct=VALUES(built_up_change_pct), change_class=VALUES(change_class),
                           reliable=VALUES(reliable), is_significant=VALUES(is_significant)""", clean(ch, ccols))

            # ---- model registry (the new run becomes the active one)
            sel = metrics["selected"]
            cur.execute("UPDATE model_runs SET is_active=0 WHERE task='heat_risk_classification'")
            summary = {k: metrics[k] for k in ("future_year_holdout", "leave_one_year_out", "spatial_out_of_fold_all_years",
                                               "confusion_matrix_holdout", "data_is_synthetic") if k in metrics}
            summary["cv_f1_macro"] = sel["cv_f1_macro"]
            cur.execute("""INSERT INTO model_runs (model_name, feature_set, features, hyperparameters, label_scheme, metrics,
                                                   cv_scheme, train_years, artifact_path, is_active)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,1)""",
                        (sel["model"], sel["feature_set"], jdump(sel["features"]), jdump(sel["params"]),
                         jdump(metrics["label_scheme"]), jdump(summary),
                         f"spatial block StratifiedGroupKFold({C.CV_FOLDS}), {C.SPATIAL_BLOCK_DEG} deg blocks",
                         jdump(metrics["train_years"]), metrics["model_path"]))
            run_id = cur.lastrowid
            imp = pd.read_csv(out / "feature_importance.csv")
            imp["run"] = run_id
            many(cur, "INSERT INTO feature_importances (model_run_id, feature, importance) VALUES (%s,%s,%s)",
                 clean(imp, ["run", "feature", "importance"]))

            # ---- predictions
            pr = pd.read_csv(out / "predictions.csv")
            pr["zone_id"], pr["period_id"], pr["run"] = pr["zone_code"].map(zid), pr["year"].map(pid), run_id
            for c in ("prob_low", "prob_medium", "prob_high", "prob_very_high"):
                pr[c] = pr[c].clip(0, 1)
            pr["risk_score"] = pr["risk_score"].clip(0, 3)
            pcols = ["zone_id", "period_id", "run", "predicted_risk", "prob_low", "prob_medium", "prob_high",
                     "prob_very_high", "risk_score", "prediction_basis"]
            many(cur, """INSERT IGNORE INTO heat_risk_predictions (zone_id, period_id, model_run_id, predicted_risk, prob_low,
                         prob_medium, prob_high, prob_very_high, risk_score, prediction_basis)
                         VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""", clean(pr, pcols))

            # ---- anomalies (measurements refreshed; review status/notes preserved)
            an = pd.read_csv(out / "anomalies.csv")
            if len(an):
                an["zone_id"], an["period_id"] = an["zone_code"].map(zid), an["year"].map(pid)
                an["persisted_next_period"] = an["persisted_next_period"].map(
                    {True: 1, False: 0, "True": 1, "False": 0, "true": 1, "false": 0})
                acols = ["zone_id", "period_id", "ndvi_change", "ndvi_change_adj", "robust_z", "area_lost_ha",
                         "built_up_change_pct", "signature", "persisted_next_period", "severity"]
                many(cur, """INSERT INTO anomalies (zone_id, period_id, ndvi_change, ndvi_change_adj, robust_z, area_lost_ha,
                               built_up_change_pct, signature, persisted_next_period, severity)
                             VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                             ON DUPLICATE KEY UPDATE ndvi_change=VALUES(ndvi_change), ndvi_change_adj=VALUES(ndvi_change_adj),
                               robust_z=VALUES(robust_z), area_lost_ha=VALUES(area_lost_ha),
                               built_up_change_pct=VALUES(built_up_change_pct), signature=VALUES(signature),
                               persisted_next_period=VALUES(persisted_next_period), severity=VALUES(severity)""",
                     clean(an, acols))

            # ---- recommendations
            rc = pd.read_csv(out / "recommendations.csv")
            rc["zone_id"], rc["period_id"], rc["run"] = rc["zone_code"].map(zid), rc["year"].map(pid), run_id
            rcols = ["zone_id", "period_id", "run", "rec_type", "priority_rank", "priority_score", "heat_component",
                     "population_component", "suitability_component", "cooling_component", "plantable_area_ha",
                     "est_cooling_c", "rationale"]
            many(cur, """INSERT INTO recommendations (zone_id, period_id, model_run_id, rec_type, priority_rank, priority_score,
                           heat_component, population_component, suitability_component, cooling_component,
                           plantable_area_ha, est_cooling_c, rationale)
                         VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                         ON DUPLICATE KEY UPDATE model_run_id=VALUES(model_run_id), rec_type=VALUES(rec_type),
                           priority_rank=VALUES(priority_rank), priority_score=VALUES(priority_score),
                           heat_component=VALUES(heat_component), population_component=VALUES(population_component),
                           suitability_component=VALUES(suitability_component), cooling_component=VALUES(cooling_component),
                           plantable_area_ha=VALUES(plantable_area_ha), est_cooling_c=VALUES(est_cooling_c),
                           rationale=VALUES(rationale)""", clean(rc, rcols))

            # ---- regression results (replaced)
            rg = pd.read_csv(out / "regression_results.csv")
            rg["city"] = city_id
            rg["period_id"] = rg["year"].map(lambda y: pid.get(int(y)) if pd.notna(y) else None)
            cur.execute("DELETE FROM regression_results WHERE city_id=%s", (city_id,))
            many(cur, """INSERT INTO regression_results (city_id, method, period_id, coefficient, unit, ci_low, ci_high,
                           r_squared, n_obs, controls) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                 clean(rg, ["city", "method", "period_id", "coef", "unit", "ci_low", "ci_high", "r_squared", "n_obs", "controls"]))

            counts = {}
            for t in ("zones", "environmental_readings", "change_detection", "heat_risk_predictions", "anomalies",
                      "recommendations", "regression_results", "model_runs"):
                cur.execute(f"SELECT COUNT(*) FROM {t}")
                counts[t] = cur.fetchone()[0]
        con.commit()
        print("loaded OK. Row counts:", counts, f"| active model_run_id = {run_id}")
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dsn", default=os.environ.get("DATABASE_URL"), help="defaults to $DATABASE_URL")
    a = ap.parse_args()
    if not a.dsn:
        raise SystemExit('Set DATABASE_URL first, e.g.  $env:DATABASE_URL = "mysql://root:password@localhost:3306/urban_green"')
    load(a.dsn)