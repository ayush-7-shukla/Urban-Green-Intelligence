"""Evaluate frozen thresholds against archived validation predictions only."""
from __future__ import annotations

import json

from src.heat_risk.evaluation import write_evaluation


def main() -> None:
    result = write_evaluation()
    demo = result["classified"]
    demo = demo.loc[
        demo["region_name"].eq("Clement Town")
        & demo["model_name"].eq("ridge_regression")
        & demo["forecast_horizon_hours"].eq(24)
        & demo["target_acquisition_time"].astype(str).str.startswith("2026-05-17")
    ]
    print(json.dumps({
        "metrics": result["metrics"].to_dict(orient="records"),
        "acquisition_balanced_metrics": result["acquisition_balanced"].to_dict(orient="records"),
        "classification_status_rows": result["artifact"]["classification_status_rows"],
        "demo_cell_count": len(demo),
        "demo_categories": demo["predicted_category"].value_counts(dropna=False).to_dict(),
        "demo_observed_categories": demo["observed_category"].value_counts(dropna=False).to_dict(),
        "manifest": result["artifact"],
    }, indent=2, default=str))


if __name__ == "__main__":
    main()
