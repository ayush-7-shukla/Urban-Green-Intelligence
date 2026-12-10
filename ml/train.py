"""
Train and compare Random Forest, XGBoost and their soft-voting ensemble on two feature sets.

How the evaluation is kept honest (this is what makes the reported accuracy believable):
  1. Tuning uses SPATIAL block cross-validation on the training years only. A 4 km block is
     never split between train and validation, so models are scored on places they haven't seen.
  2. The latest labelled year is never touched during tuning or model selection. Its score is the
     headline "predict next year" number.
  3. The winner is picked by cross-validation score, not by the holdout score (no peeking).
  4. Two baselines are reported so you can see whether ML actually adds anything:
     majority class, and "persistence" (assume last year's class repeats).
  5. Predictions saved for the dashboard are out-of-fold: each zone is predicted by a model
     whose training data excluded that zone's spatial block.
"""
import json
import time

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.model_selection import ParameterSampler, StratifiedGroupKFold

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

import config as C  # noqa: E402
from models import SPACES, fit_model, metrics, to_py  # noqa: E402


def _folds(y, groups, n_splits=C.CV_FOLDS):
    cv = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=C.SEED)
    return list(cv.split(np.zeros(len(y)), y, groups))


def _cv_f1(name, params, X, y, folds):
    s = []
    for tr, va in folds:
        m = fit_model(name, params, X.iloc[tr], y[tr])
        s.append(f1_score(y[va], m.predict(X.iloc[va]), average="macro"))
    return float(np.mean(s)), float(np.std(s))


def tune(name, X, y, folds, n_iter, log):
    trials = []
    for i, p in enumerate(ParameterSampler(SPACES[name], n_iter=n_iter, random_state=C.SEED)):
        p = to_py(p)
        mean, std = _cv_f1(name, p, X, y, folds)
        trials.append({"model": name, "cv_f1_macro": mean, "cv_f1_std": std, "params": json.dumps(p)})
        if (i + 1) % 5 == 0 or i == n_iter - 1:
            best = max(t["cv_f1_macro"] for t in trials)
            log(f"      {name:<12} trial {i + 1:>2}/{n_iter}  best CV macro-F1 so far {best:.4f}")
    best = max(trials, key=lambda t: t["cv_f1_macro"])
    return json.loads(best["params"]), best["cv_f1_macro"], best["cv_f1_std"], trials


def permutation_importance_f1(model, X, y, n_repeats=5):
    """Drop in macro-F1 when one feature is shuffled. Bigger = the model relies on it more.
    (Correlated features share credit, so read it as 'which signals matter', not exact weights.)"""
    rng = np.random.default_rng(C.SEED)
    base = f1_score(y, model.predict(X), average="macro")
    out = {}
    for col in X.columns:
        drops = []
        for _ in range(n_repeats):
            Xp = X.copy()
            Xp[col] = rng.permutation(Xp[col].to_numpy())
            drops.append(base - f1_score(y, model.predict(Xp), average="macro"))
        out[col] = float(np.mean(drops))
    return pd.Series(out).sort_values(ascending=False)


def oof_predict(df, feats, name, params, n_splits=5):
    d = df[df["has_history"]].reset_index(drop=True)
    y_split = d["risk_class"].fillna(0).astype(int).to_numpy()
    usable = d["usable"].to_numpy()
    proba = np.zeros((len(d), len(C.RISK_LABELS)))
    for tr, te in _folds(y_split, d["spatial_block"].to_numpy(), n_splits):
        tr = tr[usable[tr]]
        m = fit_model(name, params, d.loc[tr, feats], d.loc[tr, "risk_class"].astype(int).to_numpy())
        proba[te] = m.predict_proba(d.loc[te, feats])
    return d, proba


def run_training(df, n_iter=None, out_dir=C.OUT_DIR, log=print):
    n_iter = n_iter or C.TUNE_ITER
    out_dir.mkdir(parents=True, exist_ok=True)
    C.MODEL_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    pool = df[df["usable"] & df["has_history"]]
    holdout = int(pool["year"].max())                      # latest labelled year is never used for tuning
    dev = pool[pool["year"] < holdout].reset_index(drop=True)
    test = pool[pool["year"] == holdout].reset_index(drop=True)
    y_dev, y_test = dev["risk_class"].astype(int).to_numpy(), test["risk_class"].astype(int).to_numpy()
    folds = _folds(y_dev, dev["spatial_block"].to_numpy())
    log(f"  train rows {len(dev)} (years {dev.year.min()}-{dev.year.max()}) | "
        f"holdout rows {len(test)} (year {holdout}) | {len(folds)} spatial folds")

    rows, all_trials, fitted = [], [], {}

    # --- baselines (no ML) on the holdout year
    maj = np.full(len(test), np.bincount(y_dev).argmax())
    pers = np.digitize(test["lst_pct_prev"], C.RISK_QUANTILES)
    for label, pred in [("Baseline: majority class", maj), ("Baseline: persistence (last year's class)", pers)]:
        rows.append({"feature_set": "-", "model": label, "cv_f1_macro": np.nan, "cv_f1_std": np.nan,
                     **{f"test_{k}": v for k, v in metrics(y_test, pred).items() if k != "f1_per_class"}})

    # --- ML candidates
    for fs_name, feats in C.FEATURE_SETS.items():
        log(f"  [{fs_name}] {len(feats)} features")
        Xd, Xt = dev[feats], test[feats]
        tuned = {}
        for name in C.MODEL_NAMES:
            params, cv_mean, cv_std, trials = tune(name, Xd, y_dev, folds, n_iter[name], log)
            tuned[name] = {"params": params, "cv": (cv_mean, cv_std)}
            for t in trials:
                all_trials.append({"feature_set": fs_name, **t})
        ens_params = {n: tuned[n]["params"] for n in C.MODEL_NAMES}
        tuned["Ensemble"] = {"params": ens_params, "cv": _cv_f1("Ensemble", ens_params, Xd, y_dev, folds)}
        for name, info in tuned.items():
            model = fit_model(name, info["params"], Xd, y_dev)
            m = metrics(y_test, model.predict(Xt))
            fitted[(fs_name, name)] = (model, info["params"])
            rows.append({"feature_set": fs_name, "model": name,
                         "cv_f1_macro": info["cv"][0], "cv_f1_std": info["cv"][1],
                         **{f"test_{k}": v for k, v in m.items() if k != "f1_per_class"},
                         "_test_f1_per_class": m["f1_per_class"], "_params": info["params"]})
            log(f"    {name:<12} CV F1 {info['cv'][0]:.4f} +/- {info['cv'][1]:.4f} | "
                f"holdout acc {m['accuracy']:.4f}  F1 {m['f1_macro']:.4f}")

    comp = pd.DataFrame(rows)
    ml = comp[comp["feature_set"] != "-"]
    best_row = ml.loc[ml["cv_f1_macro"].idxmax()]            # selection uses CV only
    fs_name, name = best_row["feature_set"], best_row["model"]
    feats = C.FEATURE_SETS[fs_name]
    model_dev, params = fitted[(fs_name, name)]
    log(f"  >> selected by spatial-CV: {name} on '{fs_name}'")

    # --- diagnostics on the selected model
    pred_test = model_dev.predict(test[feats])
    cm = confusion_matrix(y_test, pred_test, labels=[0, 1, 2, 3])
    imp = permutation_importance_f1(model_dev, test[feats], y_test)

    # --- year-to-year stability: leave-one-year-out for the selected configuration
    loyo = []
    for yr in sorted(pool["year"].unique()):
        tr_, te_ = pool[pool["year"] != yr], pool[pool["year"] == yr]
        m_ = fit_model(name, params, tr_[feats], tr_["risk_class"].astype(int).to_numpy())
        mm = metrics(te_["risk_class"].astype(int), m_.predict(te_[feats]))
        loyo.append({"year": int(yr), **{k: mm[k] for k in ("accuracy", "f1_macro", "kappa_quadratic")}})
    loyo_f1 = [r["f1_macro"] for r in loyo]
    log(f"  leave-one-year-out macro-F1: mean {np.mean(loyo_f1):.3f}, range {min(loyo_f1):.3f}-{max(loyo_f1):.3f}")

    # --- out-of-fold predictions for every zone-year (what the dashboard shows)
    d_all, proba = oof_predict(df, feats, name, params)
    ok = d_all["usable"].to_numpy()
    oof_metrics = metrics(d_all.loc[ok, "risk_class"].astype(int), proba[ok].argmax(1))
    cls = proba.argmax(1)
    preds = pd.DataFrame({
        "zone_code": d_all["zone_code"], "year": d_all["year"],
        "predicted_class": cls, "predicted_risk": [C.RISK_LABELS[i] for i in cls],
        "prob_low": proba[:, 0], "prob_medium": proba[:, 1], "prob_high": proba[:, 2],
        "prob_very_high": proba[:, 3], "risk_score": proba @ np.arange(4),
        "prediction_basis": "out_of_fold"})

    # --- final model on every usable row (for scoring new years)
    final = fit_model(name, params, pool[feats], pool["risk_class"].astype(int).to_numpy())
    model_path = C.MODEL_DIR / "heat_risk_model.joblib"
    joblib.dump({"model": final, "name": name, "feature_set": fs_name, "features": feats,
                 "params": params, "risk_labels": C.RISK_LABELS, "quantiles": C.RISK_QUANTILES}, model_path)

    # --- save artefacts
    public = comp[[c for c in comp.columns if not c.startswith("_")]]
    public.to_csv(out_dir / "model_comparison.csv", index=False)
    pd.DataFrame(all_trials).to_csv(out_dir / "tuning_trials.csv", index=False)
    preds.to_csv(out_dir / "predictions.csv", index=False)
    imp.rename("importance").rename_axis("feature").reset_index().to_csv(out_dir / "feature_importance.csv", index=False)
    summary = {
        "selected": {"model": name, "feature_set": fs_name, "features": feats, "params": params,
                     "cv_f1_macro": float(best_row["cv_f1_macro"]), "cv_f1_std": float(best_row["cv_f1_std"])},
        "future_year_holdout": {"year": holdout, "n": int(len(test)),
                                **metrics(y_test, pred_test)},
        "leave_one_year_out": {"per_year": loyo, "f1_macro_mean": float(np.mean(loyo_f1)),
                               "f1_macro_min": float(min(loyo_f1)), "f1_macro_max": float(max(loyo_f1))},
        "spatial_out_of_fold_all_years": {"n": int(ok.sum()), **oof_metrics},
        "confusion_matrix_holdout": cm.tolist(),
        "label_scheme": {"quantiles": list(C.RISK_QUANTILES), "labels": C.RISK_LABELS},
        "train_years": sorted(int(y) for y in dev["year"].unique()),
        "model_path": str(model_path),
    }
    (out_dir / "metrics.json").write_text(json.dumps(summary, indent=2))
    _plots(comp, cm, imp, out_dir, holdout)
    log(f"  training finished in {(time.time() - t0) / 60:.1f} min")
    return {"summary": summary, "comparison": public, "predictions": preds, "importance": imp}


def _plots(comp, cm, imp, out_dir, holdout):
    ml = comp[comp["feature_set"] != "-"].copy()
    ml["label"] = ml["model"] + " | " + ml["feature_set"].str.replace("_", " ")
    fig, ax = plt.subplots(1, 3, figsize=(20, 5.5), gridspec_kw={"width_ratios": [1.5, 1, 1]})
    x = np.arange(len(ml))
    ax[0].bar(x - 0.2, ml["cv_f1_macro"], 0.4, label="Spatial CV (train years)")
    ax[0].bar(x + 0.2, ml["test_f1_macro"], 0.4, label=f"Holdout year {holdout}")
    base = comp[comp["feature_set"] == "-"]["test_f1_macro"].max()
    ax[0].axhline(base, color="grey", ls="--", lw=1, label="Best no-ML baseline (persistence)")
    ax[0].set_xticks(x, ml["label"], fontsize=8, rotation=30, ha="right")
    ax[0].set_ylim(0.5, 0.88)
    ax[0].set_ylabel("Macro F1")
    ax[0].set_title("Model comparison")
    ax[0].legend(fontsize=8, loc="upper right")
    cmn = cm / cm.sum(axis=1, keepdims=True)
    im = ax[1].imshow(cmn, cmap="Blues", vmin=0, vmax=1)
    ax[1].set_xticks(range(4), C.RISK_LABELS, rotation=30)
    ax[1].set_yticks(range(4), C.RISK_LABELS)
    ax[1].set_xlabel("Predicted")
    ax[1].set_ylabel("Observed")
    ax[1].set_title(f"Selected model, holdout {holdout} (row-normalised)")
    for i in range(4):
        for j in range(4):
            ax[1].text(j, i, f"{cmn[i, j]:.2f}", ha="center", va="center",
                       color="white" if cmn[i, j] > 0.5 else "black", fontsize=9)
    top = imp.head(12)[::-1]
    ax[2].barh(top.index, top.values)
    ax[2].set_xlabel("Drop in macro-F1 when shuffled")
    ax[2].set_title("Permutation importance (top 12)")
    plt.tight_layout()
    plt.savefig(out_dir / "model_report.png", dpi=130)
    plt.close()
