"""Load zones + readings, validate them, derive heat-risk labels, engineer features."""
import json
import warnings

import numpy as np
import pandas as pd
from shapely.geometry import shape
from sklearn.neighbors import NearestNeighbors

import config as C

READING_COLS = ["zone_code", "year", "ndvi_mean", "ndvi_std", "lst_mean_c", "veg_pct", "built_up_pct",
                "open_land_pct", "water_pct", "road_density_km_km2", "pop_density_per_km2", "valid_pixel_pct"]


# ------------------------------------------------------------------ loading
def load_inputs(data_dir=C.DATA_DIR):
    gj = json.loads((data_dir / "zones.geojson").read_text())
    recs = []
    for f in gj["features"]:
        g = shape(f["geometry"])
        c = g.centroid
        p = f["properties"]
        # planar-degree area -> km2 (good to ~1% at city scale; the DB stores the geodesic value)
        area = g.area * (111.32 * np.cos(np.radians(c.y))) * 110.57
        recs.append(dict(zone_code=p["zone_code"], ward_name=p.get("ward_name"),
                         elevation_m=p.get("elevation_m"), slope_deg=p.get("slope_deg"),
                         lon=c.x, lat=c.y, area_km2=area))
    zones = pd.DataFrame(recs)
    readings = pd.read_csv(data_dir / "readings.csv")
    validate(zones, readings)
    return zones, readings, gj


def validate(zones, readings):
    """Fail loudly on bad input: a silent bad export is the most common cause of garbage models."""
    missing = [c for c in READING_COLS if c not in readings.columns]
    if missing:
        raise ValueError(f"readings.csv is missing columns: {missing}")
    if readings.duplicated(["zone_code", "year"]).any():
        raise ValueError("readings.csv has duplicate (zone_code, year) rows")
    unknown = set(readings.zone_code) - set(zones.zone_code)
    if unknown:
        raise ValueError(f"{len(unknown)} zone_codes in readings.csv are not in zones.geojson")
    if not readings["ndvi_mean"].dropna().between(-1, 1).all():
        raise ValueError("ndvi_mean outside [-1, 1]: check the GEE scaling (Sentinel-2 SR needs /10000)")
    if not readings["lst_mean_c"].dropna().between(-20, 80).all():
        raise ValueError("lst_mean_c outside [-20, 80]: LST must be in degrees Celsius, not Kelvin")
    if zones[["elevation_m", "slope_deg"]].isna().any().any():
        warnings.warn("Some zones lack elevation/slope; they will be median-filled.")
    sums = readings[["veg_pct", "built_up_pct", "open_land_pct", "water_pct"]].sum(axis=1)
    if (sums.sub(100).abs() > 5).mean() > 0.05:
        warnings.warn("Land-cover fractions do not sum to ~100% for >5% of rows; check the classification.")
    miss = readings[READING_COLS[2:]].isna().mean()
    if (miss > 0.10).any():
        warnings.warn(f"Columns with >10% missing values: {miss[miss > 0.10].round(2).to_dict()}")


# ------------------------------------------------------------------ labels
def add_labels(df):
    """Heat-risk class from the zone's LST rank within its own year (0=Low ... 3=Very High)."""
    df["lst_percentile"] = df.groupby("year")["lst_mean_c"].rank(pct=True)
    cls = np.digitize(df["lst_percentile"].fillna(-1), C.RISK_QUANTILES).astype(float)
    cls[df["lst_percentile"].isna().to_numpy()] = np.nan
    df["risk_class"] = cls
    df["observed_risk"] = df["risk_class"].map(dict(enumerate(C.RISK_LABELS)))
    return df


# ------------------------------------------------------------------ features
def _shifted(df, cols, k):
    """Value of `cols` from k years earlier for the same zone (NaN if that year is absent)."""
    t = df[["zone_code", "year"] + cols].copy()
    t["year"] += k
    out = df[["zone_code", "year"]].merge(t, on=["zone_code", "year"], how="left", suffixes=("", "_s"))
    return out[cols].to_numpy()


def _neighbour_means(df, zones, col, out_name):
    """Mean of `col` over the K nearest zones in the same year (spatial context / heat spill-over)."""
    xy = zones[["lon", "lat"]].to_numpy()
    xy = np.c_[xy[:, 0] * np.cos(np.radians(xy[:, 1].mean())), xy[:, 1]]
    idx = NearestNeighbors(n_neighbors=C.KNN_NEIGHBOURS + 1).fit(xy).kneighbors(xy)[1][:, 1:]
    wide = df.pivot(index="zone_code", columns="year", values=col).reindex(zones["zone_code"])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        nbr = np.nanmean(wide.to_numpy()[idx], axis=1)
    nbr = pd.DataFrame(nbr, index=wide.index, columns=wide.columns).reset_index()
    nbr = nbr.melt(id_vars="zone_code", var_name="year", value_name=out_name)
    return df.merge(nbr, on=["zone_code", "year"], how="left")


def build_features(readings, zones):
    df = readings.merge(zones[["zone_code", "lon", "lat", "elevation_m", "slope_deg", "area_km2"]],
                        on="zone_code", how="left")
    for c in ("elevation_m", "slope_deg"):
        df[c] = df[c].fillna(df[c].median())
    df = df.sort_values(["zone_code", "year"]).reset_index(drop=True)
    df = add_labels(df)

    # city-relative rank (removes year-to-year greenness/urban shifts shared by all zones)
    df["ndvi_pctile"] = df.groupby("year")["ndvi_mean"].rank(pct=True)
    df["built_pctile"] = df.groupby("year")["built_up_pct"].rank(pct=True)

    # spatial context
    for col, name in [("ndvi_mean", "ndvi_nbr_mean"), ("built_up_pct", "built_nbr_mean"),
                      ("veg_pct", "veg_nbr_mean"), ("open_land_pct", "open_nbr_mean")]:
        df = _neighbour_means(df, zones, col, name)
    df["ndvi_minus_nbr"] = df["ndvi_mean"] - df["ndvi_nbr_mean"]

    # history. Every feature below uses ONLY earlier years (or the current NDVI/land cover), never current LST.
    prev = _shifted(df, ["ndvi_mean", "built_up_pct", "veg_pct", "lst_percentile"], 1)
    prev2_ndvi = _shifted(df, ["ndvi_mean"], 2)[:, 0]
    df["ndvi_change"] = df["ndvi_mean"] - prev[:, 0]
    df["built_up_change"] = df["built_up_pct"] - prev[:, 1]
    df["veg_pct_change"] = df["veg_pct"] - prev[:, 2]
    df["lst_pct_prev"] = prev[:, 3]
    df["ndvi_trend"] = np.where(np.isnan(prev2_ndvi), df["ndvi_change"], (df["ndvi_mean"] - prev2_ndvi) / 2)
    g = df.groupby("zone_code", sort=False)
    df["ndvi_hist_mean"] = g["ndvi_mean"].transform(lambda s: s.shift(1).expanding().mean())
    df["lst_pct_hist_mean"] = g["lst_percentile"].transform(lambda s: s.shift(1).expanding().mean())

    df["has_history"] = df[C.HISTORY_FEATURES].notna().all(axis=1)
    df["usable"] = df["risk_class"].notna() & (df["valid_pixel_pct"] >= C.MIN_VALID_PIXELS)
    df["spatial_block"] = spatial_blocks(df)
    return df


def spatial_blocks(df, block_deg=C.SPATIAL_BLOCK_DEG):
    """Coarse geographic blocks. Cross-validation never splits a block, so a model is always
    scored on places it has not seen. Random splits would let neighbouring zones leak."""
    bx = np.floor((df["lon"] - df["lon"].min()) / block_deg).astype(int)
    by = np.floor((df["lat"] - df["lat"].min()) / block_deg).astype(int)
    return bx * 1000 + by
