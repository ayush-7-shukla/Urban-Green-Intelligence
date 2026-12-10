"""Generate frontend examples from successful local backend responses only."""
import json
from pathlib import Path
from fastapi.testclient import TestClient
from backend.app.main import app

OUT=Path(__file__).resolve().parents[1]/"data/demo/backend_v1"
OUT.mkdir(parents=True,exist_ok=True)
def save(name,response):
    response.raise_for_status()
    (OUT/name).write_text(json.dumps(response.json(),indent=2,allow_nan=False),encoding="utf-8")

with TestClient(app) as client:
    save("project_summary.json",client.get("/api/v1/project/summary"))
    save("regions.json",client.get("/api/v1/project/regions"))
    save("region_geometry.json",client.get("/api/v1/geometry/regions"))
    av=client.get("/api/v1/forecasts/availability",params={"region":"clement_town","model":"ridge_regression","horizon_hours":24}).json()["data"]
    combo=next(x for x in av if x["target_acquisition_time_utc"]=="2026-05-17T05:17:34.218000+00:00")
    selection={"region":"clement_town","model":"ridge_regression","horizon_hours":24,"target_acquisition_time_utc":combo["target_acquisition_time_utc"],"forecast_issue_time_utc":combo["forecast_issue_time_utc"]}
    save("forecast_availability.json",client.get("/api/v1/forecasts/availability",params={"region":"clement_town","model":"ridge_regression","horizon_hours":24}))
    save("clement_town_ridge_24h_map.json",client.get("/api/v1/forecasts/map",params=selection))
    save("clement_town_ridge_24h_summary.json",client.get("/api/v1/forecasts/summary",params=selection))
    m=client.get("/api/v1/forecasts/map",params=selection).json()["data"]
    gid=m["cells"][0]["grid_id"]
    save("sample_grid_details.json",client.get(f"/api/v1/forecasts/grid/{gid}",params=selection))
    dates=client.get("/api/v1/vegetation/availability",params={"region":"FRI"}).json()["data"]
    obs=dates[-1]["observation_date"]
    save("vegetation_map_sample.json",client.get("/api/v1/vegetation/map",params={"region":"FRI","observation_date":obs,"index":"NDVI"}))
    save("vegetation_summary_sample.json",client.get("/api/v1/vegetation/summary",params={"region":"FRI"}))
    save("historical_lst_sample.json",client.get("/api/v1/historical/lst",params={"region":"FRI","frequency":"yearly"}))
    save("historical_vegetation_sample.json",client.get("/api/v1/historical/vegetation",params={"region":"FRI","frequency":"yearly"}))
    save("model_comparison.json",client.get("/api/v1/models/comparison"))
    save("feature_importance.json",client.get("/api/v1/models/feature-importance"))
    sample=client.get("/api/v1/models/predictions/sample",params={"limit":1,"model_id":"ridge_regression"}).json()["data"][0]
    save("archived_inference_sample.json",client.post("/api/v1/inference/archived",json={"record_id":sample["record_id"],"model_id":"ridge_regression"}))
    (OUT/"openapi.json").write_text(json.dumps(client.get("/openapi.json").json(),indent=2,allow_nan=False),encoding="utf-8")
print(f"Wrote actual successful endpoint responses to {OUT}")
