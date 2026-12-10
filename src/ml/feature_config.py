"""Explicit feature configurations; identifiers and targets never enter X."""
from src.final_dataset_preparation import FEATURES_13 as ORIGINAL_13
from src.final_dataset_preparation import FEATURES_15 as CANDIDATE_15

CONFIGURATIONS = {
    "original_13_features": ORIGINAL_13,
    "candidate_15_features": CANDIDATE_15,
    # The name follows the user's approved configuration label. After the two
    # verified exclusions it contains 13 actual predictor columns.
    "effective_13_features": [c for c in CANDIDATE_15
                              if c not in {"forecast_precipitation", "weather_forecast_lead_hours"}],
}
TARGET = "target_LST_Celsius"
EFFECTIVE_FEATURES = CONFIGURATIONS["effective_13_features"]
IDENTIFIER_COLUMNS = {"record_id", "grid_id", "region_id", "region_name", "latitude", "longitude"}
FORBIDDEN_PREDICTORS = IDENTIFIER_COLUMNS | {
    TARGET, "target_time", "target_acquisition_time", "forecast_issue_time",
    "target_source_image_ids", "target_LST_Celsius", "temporal_split", "year_split",
}
