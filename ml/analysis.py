"""
Project objectives 2-4 (everything except the heat-risk classifier):
  - NDVI <-> LST regression         (how much hotter does losing greenery make a place?)
  - historical change detection     (where did NDVI really go up/down, net of city-wide noise?)
  - anomaly detection               (sudden, abnormal green-cover loss -> early warning)
  - recommendation engine           (where would planting cool the city most?)

A detected change or anomaly describes WHAT the satellite saw. It never proves WHY.
"""
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold
from xgboost import XGBRegressor

import config as C


# ====================================================================== regression
NDVI_UNIT = "degC per +0.1 NDVI"
COVER_UNIT = "degC per 10 percentage points of open land turned into vegetation"

def _demean_by(M, codes):
    out = M.copy()
    n = codes.max() + 1
    counts = np.bincount(codes, minlength=n)
    for j in range(M.shape[1]):
        out[:, j] -= (np.bincount(codes, weights=M[:, j], minlength=n) / np.maximum(counts, 1))[codes]
    return out


def _two_way_fe(d, xcols):
    """OLS of LST on xcols with zone and year fixed effects (within transformation).
    The zone effect absorbs everything permanent about a place (terrain, aspect, old buildings);
    the year effect absorbs hot/cool summers. What is left is how LST moves when NDVI moves."""
    M = d[["lst_mean_c"] + xcols].to_numpy(float)
    zc = pd.factorize(d["zone_code"])[0]
    yc = pd.factorize(d["year"])[0]
    for _ in range(8):                       # alternating projections handle unbalanced panels
        M = _demean_by(_demean_by(M, zc), yc)
    y, X = M[:, 0], M[:, 1:]
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    resid = y - X @ beta
    return beta, 1 - (resid @ resid) / (y @ y)


def ndvi_lst_regression(df, n_boot=200, seed=C.SEED):
    """Returns rows for the regression_results table. Confidence intervals come from a SPATIAL BLOCK
    bootstrap (resampling whole 4 km blocks), which respects spatial autocorrelation; plain OLS
    standard errors would be far too optimistic."""
    rng = np.random.default_rng(seed)
    d = df[df["usable"]].reset_index(drop=True)
    rows = []

    # 1) cross-section per year: LST ~ NDVI + elevation
    for year, g in d.groupby("year"):
        X = np.c_[np.ones(len(g)), g["ndvi_mean"], g["elevation_m"]]
        beta = np.linalg.lstsq(X, g["lst_mean_c"].to_numpy(), rcond=None)[0]
        pred = X @ beta
        r2 = 1 - ((g["lst_mean_c"] - pred) ** 2).sum() / ((g["lst_mean_c"] - g["lst_mean_c"].mean()) ** 2).sum()
        rows.append(dict(method="cross_section_ols", year=int(year), coef=beta[1] * 0.1, unit=NDVI_UNIT,
                         ci_low=np.nan, ci_high=np.nan, r_squared=r2, n_obs=len(g),
                         controls="elevation_m"))

    # 2) pooled two-way fixed effects, two specifications
    blocks = d["spatial_block"].to_numpy()
    uniq = np.unique(blocks)
    pos = {b: np.where(blocks == b)[0] for b in uniq}
    for xcols, label in [(["ndvi_mean"], "none"), (["ndvi_mean", "built_up_pct"], "built_up_pct")]:
        beta, r2 = _two_way_fe(d, xcols)
        boots = []
        for _ in range(n_boot):
            idx = np.concatenate([pos[b] for b in rng.choice(uniq, size=len(uniq), replace=True)])
            boots.append(_two_way_fe(d.iloc[idx], xcols)[0][0] * 0.1)
        rows.append(dict(method="two_way_fixed_effects", year=None, coef=beta[0] * 0.1, unit=NDVI_UNIT,
                         ci_low=float(np.percentile(boots, 2.5)), ci_high=float(np.percentile(boots, 97.5)),
                         r_squared=r2, n_obs=len(d), controls=label))
    rows.append(land_cover_cooling_effect(d, uniq, pos, n_boot, rng))
    return pd.DataFrame(rows)


def _cover_fit(d):
    yd = pd.get_dummies(d["year"], drop_first=True).to_numpy(float)
    X = np.c_[np.ones(len(d)), d[["veg_pct", "open_land_pct", "water_pct", "elevation_m", "road_density_km_km2"]].to_numpy(),
              np.log1p(d["pop_density_per_km2"].to_numpy()), yd]
    y = d["lst_mean_c"].to_numpy()
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    r2 = 1 - ((y - X @ beta) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    return (beta[1] - beta[2]) * 10, r2        # veg vs open, both measured against built-up; x10 -> per 10 pp


def land_cover_cooling_effect(d, uniq, pos, n_boot, rng):
    """What planting is worth: LST ~ land-cover shares (built-up = reference) + elevation + roads + population
    + year effects. The gap between the vegetation and open-land coefficients is the temperature change when
    one percentage point of a zone goes from open land to vegetation. This is the figure used for the
    'est_cooling_c' in recommendations. It is more trustworthy than the NDVI fixed-effects slope, which is
    attenuated by noise in year-to-year NDVI."""
    est, r2 = _cover_fit(d)
    boots = [_cover_fit(d.iloc[np.concatenate([pos[b] for b in rng.choice(uniq, size=len(uniq), replace=True)])])[0]
             for _ in range(n_boot)]
    return dict(method="land_cover_composition_ols", year=None, coef=est, unit=COVER_UNIT,
                ci_low=float(np.percentile(boots, 2.5)), ci_high=float(np.percentile(boots, 97.5)),
                r_squared=r2, n_obs=len(d), controls="elevation, road density, log population, year effects")


def lst_regressor_cv(df):
    """Regression-based ML: predict LST (deg C) from surface features, scored on unseen spatial blocks."""
    d = df[df["usable"]].reset_index(drop=True)
    X, y = d[C.SURFACE_FEATURES], d["lst_mean_c"].to_numpy()
    pred = np.zeros(len(d))
    for tr, te in GroupKFold(n_splits=C.CV_FOLDS).split(X, y, d["spatial_block"]):
        m = XGBRegressor(n_estimators=400, learning_rate=0.05, max_depth=5, subsample=0.8,
                         colsample_bytree=0.8, tree_method="hist", n_jobs=-1, random_state=C.SEED)
        pred[te] = m.fit(X.iloc[tr], y[tr]).predict(X.iloc[te])
    return {"r2_spatial_cv": float(r2_score(y, pred)),
            "rmse_c_spatial_cv": float(np.sqrt(mean_squared_error(y, pred))), "n": int(len(d))}


# ====================================================================== change detection
def _robust_z(x, ref):
    med = np.nanmedian(ref)
    mad = np.nanmedian(np.abs(ref - med))
    return (x - med) / (1.4826 * mad) if mad > 0 else x * 0.0


def pair_change(df, a, b):
    """Change in NDVI / LST / built-up between year a and year b, net of the city-wide median change.
    Subtracting the median removes offsets that hit EVERY zone alike (wetter year, haze, sensor
    differences), leaving local change. Zones with too many cloudy pixels are flagged unreliable."""
    A = df[df["year"] == a].set_index("zone_code")
    B = df[df["year"] == b].set_index("zone_code")
    common = A.index.intersection(B.index)
    A, B = A.loc[common], B.loc[common]
    reliable = ((A["valid_pixel_pct"] >= C.MIN_VALID_PIXELS) & (B["valid_pixel_pct"] >= C.MIN_VALID_PIXELS)).to_numpy()
    d_ndvi = (B["ndvi_mean"] - A["ndvi_mean"]).to_numpy()
    adj = d_ndvi - np.nanmedian(d_ndvi[reliable])
    z = _robust_z(adj, adj[reliable])
    d_lst = (B["lst_mean_c"] - A["lst_mean_c"]).to_numpy()
    cls = np.select([adj <= -C.CHANGE_MAJOR, adj <= -C.CHANGE_MODERATE, adj >= C.CHANGE_MAJOR,
                     adj >= C.CHANGE_MODERATE], ["Major Loss", "Moderate Loss", "Major Gain", "Moderate Gain"],
                    "Stable")
    out = pd.DataFrame({
        "zone_code": common, "year_from": a, "year_to": b,
        "ndvi_from": A["ndvi_mean"].to_numpy(), "ndvi_to": B["ndvi_mean"].to_numpy(),
        "ndvi_change": d_ndvi, "ndvi_change_adj": adj, "robust_z": z,
        "lst_change_adj_c": d_lst - np.nanmedian(d_lst[reliable]),
        "built_up_change_pct": (B["built_up_pct"] - A["built_up_pct"]).to_numpy(),
        "veg_pct_change": (B["veg_pct"] - A["veg_pct"]).to_numpy(),
        "change_class": cls, "reliable": reliable})
    out["is_significant"] = out["reliable"] & (out["robust_z"].abs() >= C.CHANGE_MIN_Z) & (out["change_class"] != "Stable")
    return out


def detect_changes(df):
    years = sorted(df["year"].unique())
    pairs = list(zip(years[:-1], years[1:])) + [(years[0], years[-1])]   # year-on-year + whole period
    return pd.concat([pair_change(df, a, b) for a, b in pairs], ignore_index=True)


# ====================================================================== anomalies
def detect_anomalies(df, zones):
    area_ha = zones.set_index("zone_code")["area_km2"] * 100
    years = sorted(df["year"].unique())
    found = []
    for a, b in zip(years[:-1], years[1:]):
        ch = pair_change(df, a, b)
        hit = ch[ch["reliable"] & (ch["ndvi_change_adj"] <= -C.ANOMALY_MIN_DROP)
                 & (ch["robust_z"] <= C.ANOMALY_MIN_Z) & (ch["ndvi_from"] >= C.ANOMALY_MIN_PREV_NDVI)
                 & (-ch["veg_pct_change"] >= C.ANOMALY_MIN_VEG_LOSS_PP)].copy()
        if hit.empty:
            continue
        # did the loss persist? (clearing persists; a cloud/noise artefact usually bounces back)
        if b + 1 in years:
            later = pair_change(df, a, b + 1).set_index("zone_code")["ndvi_change_adj"]
            hit["persisted_next_period"] = (hit["zone_code"].map(later) <= -0.5 * C.ANOMALY_MIN_DROP).astype(object)
        else:
            hit["persisted_next_period"] = None
        found.append(hit)
    if not found:
        return pd.DataFrame()
    an = pd.concat(found, ignore_index=True)
    an["severity"] = np.select(
        [(an["ndvi_change_adj"] <= C.ANOMALY_HIGH[1]) | (an["robust_z"] <= C.ANOMALY_HIGH[0]),
         (an["ndvi_change_adj"] <= C.ANOMALY_MEDIUM[1]) | (an["robust_z"] <= C.ANOMALY_MEDIUM[0])],
        ["High", "Medium"], "Low")
    an["signature"] = np.where(an["built_up_change_pct"] >= C.BUILTUP_GAIN_SIGNATURE,
                               "vegetation_loss_with_built_up_gain", "vegetation_loss_only")
    an["area_lost_ha"] = (-an["veg_pct_change"]).clip(lower=0) / 100 * an["zone_code"].map(area_ha)
    an = an.rename(columns={"year_to": "year"})
    return an[["zone_code", "year", "ndvi_change", "ndvi_change_adj", "robust_z", "area_lost_ha",
               "built_up_change_pct", "signature", "persisted_next_period", "severity"]]


def score_anomalies_vs_truth(anoms, truth):
    """Only meaningful on synthetic data, where the clearing events are known."""
    flagged = set(zip(anoms["zone_code"], anoms["year"])) if len(anoms) else set()
    events = set(zip(truth["zone_code"], truth["year"]))
    tp = len(flagged & events)
    miss = truth[[(z, y) not in flagged for z, y in zip(truth["zone_code"], truth["year"])]]
    return {"injected_events": len(events), "flagged": len(flagged), "true_positives": tp,
            "recall": tp / len(events) if events else None,
            "precision": tp / len(flagged) if flagged else None,
            "missed_mean_veg_loss_frac": float(miss["veg_loss_frac"].mean()) if len(miss) else None,
            "detected_mean_veg_loss_frac": float(truth.drop(miss.index)["veg_loss_frac"].mean()) if tp else None}


# ====================================================================== recommendations
def recommend(df, preds, anomalies, zones, cooling_c_per_10pp, year=None):
    """Rank zones for planting. Four 0-1 components (each a city-relative percentile) are combined with
    the weights in config.REC_WEIGHTS. Cooling is an INDICATIVE estimate: the land-cover regression effect
    applied to the plantable share of the zone's open land. It comes from observational data and is not a
    guaranteed outcome."""
    year = year or int(df["year"].max())
    d = df[df["year"] == year].merge(
        preds.loc[preds["year"] == year, ["zone_code", "predicted_risk", "risk_score"]], on="zone_code", how="left")
    d["risk_score"] = d["risk_score"].fillna(d["risk_class"])
    d["predicted_risk"] = d["predicted_risk"].fillna(d["observed_risk"])
    d = d.dropna(subset=["lst_percentile", "risk_score"]).copy()

    area_ha = d["area_km2"] * 100
    converted_pp = d["open_land_pct"] * C.PLANTABLE_FRACTION           # percentage points that could be planted
    d["est_cooling_c"] = -min(cooling_c_per_10pp, 0.0) / 10 * converted_pp
    d["plantable_area_ha"] = d["open_land_pct"] / 100 * area_ha * C.PLANTABLE_FRACTION

    d["heat_component"] = 0.5 * d["lst_percentile"] + 0.5 * d["risk_score"] / 3
    d["population_component"] = d["pop_density_per_km2"].rank(pct=True)
    d["suitability_component"] = d["open_land_pct"].rank(pct=True)
    d["cooling_component"] = d["est_cooling_c"].rank(pct=True)
    w = C.REC_WEIGHTS
    d["priority_score"] = (w["heat"] * d["heat_component"] + w["population"] * d["population_component"]
                           + w["suitability"] * d["suitability_component"] + w["cooling"] * d["cooling_component"])
    d["priority_rank"] = d["priority_score"].rank(ascending=False, method="first").astype(int)

    flagged = set(anomalies.loc[anomalies["year"] == year, "zone_code"]) if len(anomalies) else set()
    hot = d["predicted_risk"].isin(["High", "Very High"])
    d["rec_type"] = np.select(
        [d["zone_code"].isin(flagged),
         hot & (d["open_land_pct"] >= C.OPEN_LAND_FOR_PLANTING),
         hot,
         d["veg_pct"] >= 40],
        ["restore_vegetation", "new_plantation", "shade_and_green_roofs", "protect_existing_green"],
        "new_plantation")

    def why(r):
        base = (f"{r.predicted_risk} heat risk; surface temperature higher than {r.lst_percentile:.0%} of the city; "
                f"{r.pop_density_per_km2:,.0f} people/km2; {r.open_land_pct:.0f}% open land.")
        extra = {
            "restore_vegetation": " Sudden vegetation loss detected this period: inspect on the ground first.",
            "new_plantation": f" Planting ~{r.plantable_area_ha:.1f} ha could cool the zone by up to ~{r.est_cooling_c:.1f} C (indicative).",
            "shade_and_green_roofs": " Little open land left: prefer street trees, shade structures, green roofs and cool surfaces.",
            "protect_existing_green": " Already green: protect existing canopy.",
        }[r.rec_type]
        return base + extra

    d["rationale"] = d.apply(why, axis=1)
    cols = ["zone_code", "year", "rec_type", "priority_rank", "priority_score", "heat_component",
            "population_component", "suitability_component", "cooling_component",
            "plantable_area_ha", "est_cooling_c", "rationale"]
    return d.sort_values("priority_rank")[cols].reset_index(drop=True)
