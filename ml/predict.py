"""
Score a year with the saved model, e.g. after you append new rows to data/readings.csv.

    python predict.py              # latest year in readings.csv
    python predict.py --year 2026

The new year does NOT need LST (thermal) data: current LST is never a feature. If you chose the
'surface_plus_history' model, the previous year must be present in readings.csv (history features).
"""
import argparse

import joblib

import config as C
import features as F


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=None)
    args = ap.parse_args()

    bundle = joblib.load(C.MODEL_DIR / "heat_risk_model.joblib")
    zones, readings, _ = F.load_inputs()
    df = F.build_features(readings, zones)
    year = args.year or int(df["year"].max())

    rows = df[df["year"] == year]
    scored = rows.dropna(subset=bundle["features"])
    if scored.empty:
        raise SystemExit(f"No zones in {year} have all {len(bundle['features'])} features "
                         f"(model: {bundle['name']} / {bundle['feature_set']}). Is {year - 1} in readings.csv?")
    proba = bundle["model"].predict_proba(scored[bundle["features"]])
    cls = proba.argmax(axis=1)
    out = scored[["zone_code", "year"]].copy()
    out["predicted_class"] = cls
    out["predicted_risk"] = [bundle["risk_labels"][i] for i in cls]
    for i, name in enumerate(["prob_low", "prob_medium", "prob_high", "prob_very_high"]):
        out[name] = proba[:, i]
    out["risk_score"] = proba @ [0, 1, 2, 3]
    out["prediction_basis"] = "operational"
    path = C.OUT_DIR / f"predictions_operational_{year}.csv"
    out.to_csv(path, index=False)
    print(f"{len(out)}/{len(rows)} zones scored for {year} -> {path}")
    print(out["predicted_risk"].value_counts().to_string())


if __name__ == "__main__":
    main()
