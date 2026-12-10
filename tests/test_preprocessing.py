import pandas as pd

from src.preprocessing import clean_satellite


def test_sentinel_cleaning_preserves_rejected_reason():
    raw = pd.DataFrame({
        "grid_id": ["a", "b"], "valid_fraction": [0.9, 0.79],
        "NDVI": [0.4, 0.3], "NDBI": [-0.1, 0.0], "NDWI": [-0.3, -0.2],
    })
    accepted, rejected = clean_satellite(raw, dataset="sentinel2")
    assert accepted["grid_id"].tolist() == ["a"]
    assert rejected.iloc[0]["rejection_reason"] == "valid_fraction_below_threshold"
