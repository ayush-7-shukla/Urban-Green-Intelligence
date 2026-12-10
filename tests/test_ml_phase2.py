import json
import numpy as np
import pandas as pd
import pytest
import joblib
from sklearn.linear_model import LinearRegression

from src.ml.feature_config import EFFECTIVE_FEATURES
from src.ml.feature_transformations import FEATURE_CONFIGS,transform_features
from src.ml.sample_weighting import acquisition_weights
from src.ml.temporal_cv import build_rolling_folds
from src.ml.phase2_evaluation import aligned_prediction_table,diagnostic_groups
from src.ml.phase2_data import _read_partition
from src.ml.phase2_search import choose_best
from src.ml.run_ml_phase2 import _model,_fit,_feature_importance
from src.ml.inference import prepare_features
from src.ml.demo_export import export_demo


def _features(n=12):
    d={c:np.arange(n,dtype=float)+1 for c in EFFECTIVE_FEATURES}
    d["month"]=np.arange(n)%12+1
    d["forecast_horizon_hours"]=24
    d["record_id"]=[f"r{i}" for i in range(n)]
    d["target_LST_Celsius"]=np.arange(n,dtype=float)+20
    return pd.DataFrame(d)


def test_f13_f14_feature_order_and_month_replacement():
    x=_features()
    f13=transform_features(x,"F13");f14=transform_features(x,"F14")
    assert list(f13.columns)==FEATURE_CONFIGS["F13"]
    assert list(f14.columns)==FEATURE_CONFIGS["F14"]
    assert len(f13.columns)==13 and len(f14.columns)==14
    assert "month" not in f14 and f14.columns.tolist()[11:13]==["month_sin","month_cos"]
    assert f14.columns[-1]=="forecast_horizon_hours"


def test_cyclical_month_values_and_determinism():
    x=_features(12); a=transform_features(x,"F14"); b=transform_features(x,"F14")
    angle=2*np.pi*x.month.to_numpy()/12
    np.testing.assert_allclose(a.month_sin,np.sin(angle))
    np.testing.assert_allclose(a.month_cos,np.cos(angle))
    pd.testing.assert_frame_equal(a,b)


@pytest.mark.parametrize("month",[0,13,np.nan,np.inf,1.5])
def test_cyclical_month_rejects_invalid_month(month):
    x=_features(1);x["month"]=x.month.astype(float);x.loc[0,"month"]=month
    with pytest.raises(ValueError):transform_features(x,"F14")


def test_acquisition_weights_equalize_group_totals_and_mean_one():
    ids=["a"]*10+["b"]*4+["c"]
    w=acquisition_weights(ids,"W1")
    assert np.isclose(w.mean(),1.0)
    totals=pd.DataFrame({"acq":ids,"w":w}).groupby("acq").w.sum()
    assert np.allclose(totals.to_numpy(),totals.iloc[0])
    np.testing.assert_array_equal(acquisition_weights(ids,"W0"),np.ones(len(ids)))


def _fold_metadata():
    rows=[]
    origin=pd.Timestamp("2025-01-01",tz="UTC")
    for i in range(21):
        acquisition=origin+pd.Timedelta(days=i)
        issue=acquisition-pd.Timedelta(hours=72)
        available=acquisition+pd.Timedelta(hours=24)
        for j in range(2):
            rows.append({"record_id":f"{i}-{j}","target_acquisition_time":acquisition,"forecast_issue_time":issue+pd.Timedelta(hours=j),"target_label_available_at_estimated":available})
    return pd.DataFrame(rows)


def test_rolling_folds_keep_acquisitions_together_and_purge_by_availability():
    folds=build_rolling_folds(_fold_metadata())
    assert len(folds)==3
    for f in folds:
        assert f["leakage_check_pass"]
        assert set(f["train_record_ids"]).isdisjoint(f["validation_record_ids"])
        assert f["clearance_hours"]>=0
        train_acqs=set(f["train_acquisition_times"]);valid_acqs=set(f["validation_acquisition_times"])
        assert train_acqs.isdisjoint(valid_acqs)
        assert max(train_acqs)<min(valid_acqs)
        assert len(f["train_record_ids"])%2==0
        assert all(pd.Timestamp(a) not in train_acqs for a in f["purged_acquisition_times"])
    assert len(folds[0]["purged_acquisition_times"])>0


def test_duplicate_acquisition_metadata_id_is_rejected():
    x=_fold_metadata();x.loc[1,"record_id"]=x.loc[0,"record_id"]
    with pytest.raises(ValueError,match="record_id"):
        build_rolling_folds(x)


def test_test_partition_reader_is_locked():
    with pytest.raises(PermissionError,match="test lock"):
        _read_partition("Test")


def test_prediction_join_aligns_by_record_id_after_shuffle():
    x=_features(4)
    meta=pd.DataFrame({"record_id":x.record_id,"grid_id":[1,2,3,4],"region_id":[1]*4,"region_name":["R"]*4,
      "latitude":[30.]*4,"longitude":[78.]*4,"forecast_issue_time":pd.date_range("2025-01-01",periods=4,tz="UTC"),
      "target_time":pd.date_range("2025-01-02",periods=4,tz="UTC"),"target_acquisition_time":pd.date_range("2025-01-02",periods=4,tz="UTC"),"forecast_horizon_hours":[24]*4})
    pred=x[["record_id","target_LST_Celsius"]].rename(columns={"target_LST_Celsius":"predicted_LST_Celsius"}).iloc[::-1].reset_index(drop=True)
    result=aligned_prediction_table(x,meta,pred,"probe")
    assert np.allclose(result.predicted_LST_Celsius,result.actual_LST_Celsius)
    assert result.record_id.tolist()==x.record_id.tolist()


def test_selection_uses_internal_acquisition_balanced_metric_and_simple_tie_rule():
    d=pd.DataFrame([
      {"model_family":"ridge_regression","feature_configuration":"F14","weight_configuration":"W1","hyperparameters_json":json.dumps({"alpha":1}),"acquisition_balanced_MAE_oof_Celsius":1.00,"status":"completed"},
      {"model_family":"ridge_regression","feature_configuration":"F13","weight_configuration":"W0","hyperparameters_json":json.dumps({"alpha":10}),"acquisition_balanced_MAE_oof_Celsius":1.01,"status":"completed"},
    ])
    picked=choose_best(d,.02)
    assert picked.feature_configuration=="F13" and picked.weight_configuration=="W0"


def test_diagnostic_groups_skip_empty_categorical_bins():
    d=pd.DataFrame({"model_name":["ridge_regression"],"region_name":["R"],"actual_LST_Celsius":[20.0],
      "predicted_LST_Celsius":[21.0],"target_acquisition_time":[pd.Timestamp("2025-04-01",tz="UTC")],
      "forecast_horizon_hours":[24],"LST_age_days":[5.0],"satellite_index_age_days":[8.0]})
    groups,_=diagnostic_groups(d,{"p33":19.0,"p67":25.0,"p90":35.0})
    assert len(groups["temperature_range_metrics"])==1
    assert len(groups["observation_age_metrics"])==2


def test_scaler_is_fit_only_on_passed_training_rows():
    x=_features(6);X=x[FEATURE_CONFIGS["F13"]];y=x.target_LST_Celsius.to_numpy()
    c={"family":"linear_regression","feature":"F13","weight":"W0","params":{}}
    model=_model(c);_fit(model,c,X,y,np.ones(len(y)))
    np.testing.assert_allclose(model.named_steps["scaler"].mean_,X.mean().to_numpy())


def test_xgboost_importance_handles_feature_names_and_fallback_indices():
    class Booster:
        feature_names=["named_a","named_b","named_c"]
        def get_score(self,importance_type):return {"named_a":2.5,"f2":1.25}
    class Model:
        def get_booster(self):return Booster()
    imp=_feature_importance("xgboost",Model(),["named_a","named_b","named_c"])
    assert imp.importance.tolist()==[2.5,0.0,1.25]


def test_inference_preparation_obeys_saved_feature_order():
    x=_features(4)
    spec={"feature_configuration":"F14","feature_names":FEATURE_CONFIGS["F14"]}
    X=prepare_features(x,spec)
    assert list(X.columns)==spec["feature_names"]
    assert X.shape==(4,14)


def test_model_reload_preserves_predictions(tmp_path):
    x=_features(8);X=transform_features(x,"F13");y=x.target_LST_Celsius.to_numpy()
    model=LinearRegression().fit(X,y);expected=model.predict(X);path=tmp_path/"reload.joblib";joblib.dump(model,path)
    loaded=joblib.load(path);np.testing.assert_allclose(loaded.predict(X),expected,rtol=1e-12,atol=1e-12)


def test_frontend_demo_export_has_coverage_and_validation_schema(tmp_path,monkeypatch):
    import src.ml.demo_export as mod
    monkeypatch.setattr(mod,"DEMO",tmp_path)
    x=_features(4)
    meta=pd.DataFrame({"record_id":x.record_id,"grid_id":[1,2,3,4],"region_id":[1]*4,"region_name":["R"]*4,
      "latitude":[30.]*4,"longitude":[78.]*4,"forecast_issue_time":pd.date_range("2025-01-01",periods=4,tz="UTC"),
      "target_time":pd.date_range("2025-01-02",periods=4,tz="UTC"),"target_acquisition_time":pd.date_range("2025-01-02",periods=4,tz="UTC"),"forecast_horizon_hours":[24]*4})
    raw=x[["record_id","target_LST_Celsius"]].rename(columns={"target_LST_Celsius":"predicted_LST_Celsius"}).copy()
    preds=aligned_prediction_table(x,meta,raw,"linear_regression")
    comp=pd.DataFrame([{"model_name":"linear_regression","MAE_Celsius":0.0}])
    metric=pd.DataFrame([{"model_name":"linear_regression","region_name":"R","MAE_Celsius":0.0}])
    imp=pd.DataFrame([{"model_name":"linear_regression","feature":"month","importance":0.0}])
    manifest=export_demo(x,meta,preds,comp,metric,metric,imp,"linear_regression")
    out=pd.read_csv(tmp_path/"UGI_Dashboard_Validation_Predictions.csv")
    assert len(out)==4 and {"grid_id","region_name","actual_LST_Celsius","predicted_LST_Celsius","model_name"}.issubset(out.columns)
    assert manifest["test_data_included"] is False
    assert manifest["geometry"]["grid_metadata_contains_polygon_geometry"] is False
