"""Load exported batches, preserve raw files, and apply documented quality gates."""
from __future__ import annotations

from pathlib import Path

import pandas as pd


def load_batches(directory: str | Path, pattern: str = "*.csv") -> pd.DataFrame:
    files = sorted(Path(directory).glob(pattern))
    if not files:
        raise FileNotFoundError(f"No raw batch CSVs found under {directory}")
    return pd.concat((pd.read_csv(path, dtype={"grid_id": "string"}) for path in files), ignore_index=True)


def clean_satellite(raw: pd.DataFrame, *, minimum_valid_fraction: float = 0.80,
                    dataset: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return quality-passing observations and rejected rows with explicit reasons."""
    if not 0 <= minimum_valid_fraction <= 1:
        raise ValueError("minimum_valid_fraction must be within [0, 1]")
    frame = raw.copy()
    coverage = pd.to_numeric(frame.get("valid_fraction"), errors="coerce")
    frame["valid_fraction"] = coverage
    reasons = pd.Series("", index=frame.index, dtype="object")
    reasons.loc[coverage.isna()] = "missing_valid_fraction"
    reasons.loc[coverage.notna() & coverage.lt(minimum_valid_fraction)] = "valid_fraction_below_threshold"
    if dataset == "sentinel2":
        for column in ("NDVI", "NDBI", "NDWI"):
            if column not in frame:
                raise ValueError(f"Sentinel-2 output missing {column}")
            values = pd.to_numeric(frame[column], errors="coerce")
            reasons.loc[(reasons == "") & values.isna()] = f"missing_{column}"
            reasons.loc[(reasons == "") & ~values.between(-1.000001, 1.000001)] = f"invalid_{column}"
    elif dataset == "landsat":
        values = pd.to_numeric(frame["LST_Celsius"], errors="coerce")
        reasons.loc[(reasons == "") & values.isna()] = "missing_LST_Celsius"
        # Physically broad guardrail only; plausible extremes are retained for audit.
        reasons.loc[(reasons == "") & ~values.between(-80, 85)] = "LST_outside_physical_guardrail"
    else:
        raise ValueError("dataset must be 'sentinel2' or 'landsat'")
    frame["quality_pass"] = reasons.eq("")
    frame["rejection_reason"] = reasons.replace("", pd.NA)
    return frame.loc[frame["quality_pass"]].copy(), frame.loc[~frame["quality_pass"]].copy()


def save_cleaned_pair(accepted: pd.DataFrame, rejected: pd.DataFrame, output_dir: str | Path,
                      stem: str) -> None:
    path = Path(output_dir)
    path.mkdir(parents=True, exist_ok=True)
    accepted.to_csv(path / f"{stem}_clean.csv", index=False)
    accepted.to_parquet(path / f"{stem}_clean.parquet", index=False)
    rejected.to_csv(path / f"{stem}_rejected.csv", index=False)
    rejected.to_parquet(path / f"{stem}_rejected.parquet", index=False)
