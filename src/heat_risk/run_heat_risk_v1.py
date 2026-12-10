"""Generate the frozen Heat Risk v1 historical seasonal thresholds."""
from __future__ import annotations

import json

from src.heat_risk.calibration import build_calibration, write_calibration_artifacts


def main() -> None:
    result = build_calibration()
    write_calibration_artifacts(result)
    print(json.dumps({
        "reference_cutoff_utc": result["cutoff"].isoformat(),
        "eligible_grid_acquisition_observations": len(result["historical"]),
        "seasonal_thresholds": result["thresholds"].to_dict(orient="records"),
        "seasonal_support": result["support"]["seasons"],
        "artifact_root": "data/app/heat_risk_v1",
        "report_root": "reports/heat_risk_v1",
    }, indent=2, default=str))


if __name__ == "__main__":
    main()
