import numpy as np
import pandas as pd

from src.ml.baselines import persistence, SEASON_MAP
from src.ml.evaluation import metric_row, prediction_table, add_skill_columns
from src.ml.feature_config import EFFECTIVE_FEATURES, FORBIDDEN_PREDICTORS


def _frame():
    return pd.DataFrame({
        "record_id": ["a", "b", "c", "d"],
        "grid_id": [1, 1, 2, 2],
        "region_name": ["north"] * 4,
        "forecast_issue_time": pd.date_range("2025-01-01", periods=4, tz="UTC"),
        "target_acquisition_time": pd.to_datetime(["2025-01-02", "2025-01-02", "2025-01-03", "2025-01-03"], utc=True),
        "forecast_horizon_hours": [24, 24, 48, 48],
        "previous_LST_Celsius": [10., 11., 12., 13.],
        "actual_LST_Celsius": [11., 10., 14., 12.],
    })


def test_effective_allowlist_excludes_leakage_and_identifiers():
    assert len(EFFECTIVE_FEATURES) == 13
    assert not (set(EFFECTIVE_FEATURES) & FORBIDDEN_PREDICTORS)
    assert "forecast_precipitation" not in EFFECTIVE_FEATURES
    assert "weather_forecast_lead_hours" not in EFFECTIVE_FEATURES


def test_persistence_uses_previous_observation():
    assert persistence(_frame()).tolist() == [10., 11., 12., 13.]


def test_metric_sign_and_acquisition_balancing():
    f=_frame()
    f["predicted_LST_Celsius"]=[12., 10., 13., 12.]
    m=metric_row("x",f)
    assert m["MAE_Celsius"] == 0.5
    assert m["bias_pred_minus_actual_Celsius"] == 0.0
    assert m["acquisitions"] == 2


def test_prediction_export_accepts_numpy_predictions_and_keeps_record_id():
    f=_frame()
    out=prediction_table(f,f.actual_LST_Celsius.to_numpy(),np.array([1.,2.,3.,4.]),"probe")
    assert out.record_id.tolist() == ["a","b","c","d"]
    assert out.signed_error_Celsius.tolist() == [-10.,-8.,-11.,-8.]


def test_common_cohort_skill_uses_baseline_rows():
    f=_frame()
    frames=[]
    for name,pred in [("persistence",[10.,11.,12.,13.]),("candidate",[11.,10.,14.,12.])]:
        q=prediction_table(f,f.actual_LST_Celsius,np.array(pred),name)
        frames.append(q)
    common=pd.concat(frames,ignore_index=True)
    comp=pd.DataFrame({"model_name":["persistence","candidate"]})
    result=add_skill_columns(comp,common).set_index("model_name")
    assert result.loc["persistence","persistence_skill"] == 0
    assert result.loc["candidate","persistence_skill"] == 1


def test_season_mapping_is_complete_for_all_months():
    assert set(SEASON_MAP) == set(range(1,13))
    assert SEASON_MAP[1] == SEASON_MAP[12] == "winter"
