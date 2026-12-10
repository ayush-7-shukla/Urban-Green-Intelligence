"""Central configuration. Every tunable number in the pipeline lives here."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "outputs"
MODEL_DIR = OUT_DIR / "models"

SEED = 42

# ---------------------------------------------------------------- study area
CITY = {"name": "Dehradun", "state": "Uttarakhand", "country": "India"}
YEARS = list(range(2019, 2026))          # used by the synthetic generator only; real runs use the years in readings.csv

# ---------------------------------------------------------------- labels
# Heat-risk class = where a zone's LST ranks among all zones IN THE SAME YEAR.
# Ranking within a year makes the label robust to hot/cool summers.
RISK_LABELS = ["Low", "Medium", "High", "Very High"]
RISK_QUANTILES = (0.25, 0.55, 0.85)      # -> 25% Low, 30% Medium, 30% High, 15% Very High

# ---------------------------------------------------------------- features
# IMPORTANT: current-year LST is deliberately NOT a feature. The label is derived
# from it, so including it makes accuracy ~100% and the model useless
# (it would just re-read the answer). Previous-year LST rank IS allowed:
# that is legitimate "predict this year from history".
SURFACE_FEATURES = [
    "ndvi_mean", "ndvi_std", "veg_pct", "built_up_pct", "open_land_pct", "water_pct",
    "road_density_km_km2", "pop_density_per_km2", "elevation_m", "slope_deg",
    "ndvi_pctile", "built_pctile",                                    # city-relative rank
    "ndvi_nbr_mean", "built_nbr_mean", "veg_nbr_mean", "open_nbr_mean",  # 8 nearest zones
    "ndvi_minus_nbr",
]
HISTORY_FEATURES = [
    "ndvi_change", "built_up_change", "veg_pct_change", "ndvi_trend",
    "ndvi_hist_mean", "lst_pct_prev", "lst_pct_hist_mean",
]
FEATURE_SETS = {
    "surface_only": SURFACE_FEATURES,
    "surface_plus_history": SURFACE_FEATURES + HISTORY_FEATURES,
}
KNN_NEIGHBOURS = 8

# ---------------------------------------------------------------- validation
SPATIAL_BLOCK_DEG = 0.04                 # ~4.4 km blocks; a block is never split across train/test
CV_FOLDS = 4
TUNE_ITER = {"RandomForest": 8, "XGBoost": 24}   # random-search trials per feature set (RF is slow, and
                                                  # less sensitive to its settings than XGBoost)
MODEL_NAMES = ["RandomForest", "XGBoost"]  # + soft-voting Ensemble of the two tuned models

# ---------------------------------------------------------------- change / anomaly
MIN_VALID_PIXELS = 60.0                  # % valid pixels required in BOTH periods
CHANGE_MODERATE = 0.05                   # |adjusted NDVI change| thresholds
CHANGE_MAJOR = 0.15
CHANGE_MIN_Z = 2.5                       # robust z-score needed to call a change significant

ANOMALY_MIN_DROP = 0.10                  # adjusted NDVI drop
ANOMALY_MIN_Z = -3.0
ANOMALY_MIN_PREV_NDVI = 0.25             # must have had vegetation to lose
ANOMALY_MIN_VEG_LOSS_PP = 10.0           # land-cover fraction must independently confirm: >= 10 pp of the zone lost vegetation
ANOMALY_HIGH = (-6.0, -0.25)             # (z, adjusted drop): either one reached -> severity High
ANOMALY_MEDIUM = (-4.5, -0.18)           # either one reached -> severity Medium
BUILTUP_GAIN_SIGNATURE = 5.0             # +% built-up that marks a "construction-like" signature

# ---------------------------------------------------------------- recommendations
REC_WEIGHTS = {"heat": 0.40, "population": 0.25, "suitability": 0.20, "cooling": 0.15}
PLANTABLE_FRACTION = 0.60                # share of open land realistically plantable
OPEN_LAND_FOR_PLANTING = 10.0            # % open land needed to recommend new plantation
