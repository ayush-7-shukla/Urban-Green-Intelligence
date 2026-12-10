from datetime import datetime, timezone

import pandas as pd

from src.weather import FORECAST_VARIABLES, OpenMeteoClient


def test_previous_runs_query_includes_every_required_variable_offset(tmp_path):
    client = OpenMeteoClient(cache_dir=tmp_path)
    seen = {}

    def fake_get(endpoint, params):
        seen.update(params)
        variables = params["hourly"].split(",")
        return {"hourly": {"time": ["2025-04-01T00:00"], **{name: [1.0] for name in variables}},
                "hourly_units": {name: "unit" for name in variables}}

    client._get = fake_get
    output = client.probe_previous_runs(30.324414, 78.041826, "2025-04-01", "2025-04-01")
    assert len(output["non_null_counts"]) == 12
    assert all(count == 1 for count in output["non_null_counts"].values())
    assert all(f"{variable}_previous_day{offset}" in seen["hourly"]
               for variable in FORECAST_VARIABLES for offset in (1, 2, 3))
    assert "no exact run ID" in output["lead_semantics"]


def test_select_run_is_conservatively_available_before_issue():
    issue = datetime(2025, 4, 2, 5, 30, tzinfo=timezone.utc)
    run = OpenMeteoClient.select_available_run(issue, availability_lag_hours=6)
    assert run == datetime(2025, 4, 1, 18, 0, tzinfo=timezone.utc)
    assert run.timestamp() + 6 * 3600 <= issue.timestamp()
