"""
End-to-end pipeline:  data -> features -> train/compare models -> analyses -> outputs/*.csv

    python run_pipeline.py --synthetic        # test everything on generated data
    python run_pipeline.py                    # use data/zones.geojson + data/readings.csv (from GEE)
    python run_pipeline.py --fast             # tiny search budget, for debugging only
"""
import argparse
import json
import sys
import time

import pandas as pd

import analysis as A
import config as C
import features as F
import train as T


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", action="store_true", help="(re)generate synthetic data first")
    ap.add_argument("--fast", action="store_true", help="tiny hyper-parameter search (debugging)")
    args = ap.parse_args()
    t0 = time.time()
    log = lambda s: print(s, flush=True)  # noqa: E731

    if args.synthetic or not (C.DATA_DIR / "readings.csv").exists():
        import synthetic_data
        synthetic_data.generate()
    synthetic = (C.DATA_DIR / "_synthetic_truth_anomalies.csv").exists()
    if synthetic:
        log("!! Running on SYNTHETIC data: metrics below validate the code, not Dehradun. !!")

    log("[1/5] loading + feature engineering")
    zones, readings, _ = F.load_inputs()
    df = F.build_features(readings, zones)
    C.OUT_DIR.mkdir(parents=True, exist_ok=True)
    df[["zone_code", "year", "lst_percentile", "observed_risk"]].to_csv(C.OUT_DIR / "readings_enriched.csv", index=False)

    log("[2/5] training + model comparison")
    n_iter = {"RandomForest": 2, "XGBoost": 3} if args.fast else None
    res = T.run_training(df, n_iter=n_iter, log=log)

    log("[3/5] NDVI <-> LST regression")
    reg = A.ndvi_lst_regression(df)
    reg.to_csv(C.OUT_DIR / "regression_results.csv", index=False)
    lstreg = A.lst_regressor_cv(df)
    cs = reg[reg.method == "cross_section_ols"].coef
    fe = reg[(reg.method == "two_way_fixed_effects") & (reg.controls == "none")].iloc[0]
    cov = reg[reg.method == "land_cover_composition_ols"].iloc[0]
    log(f"  cross-section slope: {cs.mean():+.2f} C per +0.1 NDVI (range {cs.min():+.2f} to {cs.max():+.2f} across years)")
    log(f"  within-zone (fixed-effects) slope: {fe.coef:+.2f} [95% CI {fe.ci_low:+.2f}, {fe.ci_high:+.2f}] (attenuated by NDVI noise)")
    log(f"  open land -> vegetation: {cov.coef:+.2f} C per 10 pp [95% CI {cov.ci_low:+.2f}, {cov.ci_high:+.2f}]"
        f" | XGBoost LST regressor spatial-CV R2 {lstreg['r2_spatial_cv']:.3f}")

    log("[4/5] change detection + anomalies")
    changes = A.detect_changes(df)
    changes.to_csv(C.OUT_DIR / "changes.csv", index=False)
    anomalies = A.detect_anomalies(df, zones)
    anomalies.to_csv(C.OUT_DIR / "anomalies.csv", index=False)
    log(f"  {len(changes)} change rows, {int(changes.is_significant.sum())} significant | {len(anomalies)} anomaly alerts")
    truth_score = None
    if synthetic:
        truth = pd.read_csv(C.DATA_DIR / "_synthetic_truth_anomalies.csv")
        truth = truth[truth.year > C.YEARS[0]]
        truth_score = A.score_anomalies_vs_truth(anomalies, truth)
        log(f"  vs injected truth: recall {truth_score['recall']:.2f}, precision {truth_score['precision']:.2f}")

    log("[5/5] recommendations")
    recs = A.recommend(df, res["predictions"], anomalies, zones, cooling_c_per_10pp=cov.coef)
    recs.to_csv(C.OUT_DIR / "recommendations.csv", index=False)
    log("  top 5 zones:\n" + recs.head(5)[["zone_code", "rec_type", "priority_score", "est_cooling_c"]].round(3).to_string(index=False))

    s = res["summary"]
    s["regression"] = {"cross_section_c_per_0_1_ndvi_mean": float(cs.mean()),
                       "fixed_effects_c_per_0_1_ndvi": fe[["coef", "ci_low", "ci_high"]].to_dict(),
                       "open_land_to_vegetation_c_per_10pp": cov[["coef", "ci_low", "ci_high", "r_squared"]].to_dict(),
                       "xgboost_lst_regressor": lstreg}
    s["anomaly_vs_synthetic_truth"] = truth_score
    s["data_is_synthetic"] = synthetic
    (C.OUT_DIR / "metrics.json").write_text(json.dumps(s, indent=2, default=float))
    log(f"done in {(time.time() - t0) / 60:.1f} min -> {C.OUT_DIR}")


if __name__ == "__main__":
    sys.exit(main())
