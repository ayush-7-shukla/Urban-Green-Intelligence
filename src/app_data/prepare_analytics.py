"""Reuse frozen Phase 1/2 analytics and build chart-ready application metadata."""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
from src.app_data.common import *


def _read(rel): return pd.read_csv(ROOT/rel)
def _records(df): return clean_json_value(df.to_dict("records"))
def _write(rel,obj): atomic_json(APP/rel,obj)


def prepare_model_analytics() -> dict:
    cmp=_read("reports/ml_phase2/model_comparison.csv")
    phase=_read("reports/ml_phase2/phase1_vs_phase2_comparison.csv")
    cv=_read("reports/ml_phase2/cross_validation_summary.csv")
    hor=_read("reports/ml_phase2/common_horizon_metrics.csv")
    reg=_read("reports/ml_phase2/region_metrics.csv")
    acq=_read("reports/ml_phase2/acquisition_metrics.csv")
    imp=_read("models/ml_phase2_v1/feature_importance.csv")
    trva=_read("reports/ml_phase2/overfitting_metrics.csv")
    chosen=json.loads((ROOT/"reports/ml_phase2/selected_configurations.json").read_text(encoding="utf-8"))
    manifest=json.loads((ROOT/"models/ml_phase2_v1/model_manifest.json").read_text(encoding="utf-8"))
    saved=manifest.get("models",{}); metrics=cmp.set_index("model_name").to_dict("index")
    descriptions={
      "historical_climatology":("Historical climatology","baseline","Issue-time-eligible historical grid/season reference.","Strongest overall external validation benchmark.",False),
      "persistence":("Persistence","baseline","Carries prior observed LST forward.","Simple baseline; weak validation result in this cohort.",False),
      "linear_regression":("Linear Regression","trained_ml","Direct F13 regression with acquisition-balanced W1 fit.","Frozen using internal rolling-origin acquisition-balanced MAE.",True),
      "ridge_regression":("Ridge Regression","trained_ml","L2-regularized direct F13 regression, alpha=1000, W1.","Recommended experimental ML demonstration, selected internally before validation.",True),
      "random_forest":("Random Forest","trained_ml","Regularized depth-8, 100-tree forest with larger leaves.","Phase 2 increased tree regularization; validation improved over Phase 1.",True),
      "xgboost":("XGBoost","trained_ml","CPU histogram boosting using the Phase 1 reference hyperparameters.","Lowest row-level validation MAE among learned models; climatology remains better.",True)}
    records=[]
    for name in MODELS_ORDER:
        display,category,desc,rationale,trained=descriptions[name]; m=metrics[name]; e=saved.get(name,{})
        records.append({"model_id":name,"display_name":display,"category":category,"model_version":e.get("model_version","ml_phase1_baseline"),"description":desc,
          "validation_metrics":{k:m.get(k) for k in ["records","acquisitions","MAE_Celsius","RMSE_Celsius","R2","bias_pred_minus_actual_Celsius","acquisition_balanced_MAE_Celsius","within_1C_pct","within_2C_pct","within_3C_pct","p90_absolute_error_Celsius"]},
          "supported_horizons_hours":HORIZONS,"trained_ml_model":trained,"saved_inference_artifact_exists":bool(e.get("artifact_path")),"artifact_reference":e.get("artifact_path"),"selection_rationale":rationale,
          "recommended_experimental_ml_model":name=="ridge_regression","strongest_overall_validation_benchmark":name=="historical_climatology","lowest_row_level_validation_MAE_among_learned_ML_models":name=="xgboost","mode":"Archived validation forecast demonstration"})
    _write("models/model_registry.json",{"version":APP_VERSION,"mode":"Archived validation forecast demonstration","target":"clear-sky daytime Landsat LST, Celsius","metrics_cohort":{"partition":"validation","rows_per_model":20078,"acquisitions":7},"models":records,"test_included":False})
    _write("models/model_comparison.json",{"cohort":{"partition":"validation","records_per_model":20078,"acquisitions":7,"test_used":False},"metrics":_records(cmp)})
    _write("models/phase1_vs_phase2.json",{"results":_records(phase),"interpretation":"Positive MAE improvement means Phase 2 error decreased. R² is not percentage accuracy."})
    _write("models/temporal_cv_summary.json",{"selection_metric":"acquisition_balanced_MAE_oof_Celsius","external_validation_used_for_selection":False,"frozen_before_validation":True,"selected_configurations":chosen,"candidates":_records(cv)})
    for name,frame in [("horizon_metrics.json",hor),("region_metrics.json",reg),("acquisition_metrics.json",acq)]: _write("models/"+name,{"metrics":_records(frame)})
    _write("models/feature_importance.json",{"measures":[{"importance_type":str(k),"interpretation":"Model-specific scale; not causal and not directly comparable across importance types.","values":_records(g.sort_values("importance",ascending=False))} for k,g in imp.groupby("importance_type",sort=True)],"test_used":False})
    _write("models/training_validation_metrics.json",{"metrics":_records(trva),"note":"Training metrics are descriptive, not model-selection criteria."})
    charts={"model_mae":cmp[["model_name","MAE_Celsius"]],"model_rmse":cmp[["model_name","RMSE_Celsius"]],"model_r2":cmp[["model_name","R2"]],"model_bias":cmp[["model_name","bias_pred_minus_actual_Celsius"]],
      "phase1_vs_phase2_mae":phase[["model_name","phase1_MAE_Celsius","phase2_MAE_Celsius","percentage_MAE_improvement"]],"training_vs_validation_mae":trva[["model_name","phase","training_MAE_Celsius","validation_MAE_Celsius"]],
      "horizon_comparison":hor,"region_model_performance":reg,"acquisition_performance":acq,"feature_importance":imp,"temporal_cv_structure":pd.read_csv(ROOT/"reports/ml_phase2/temporal_fold_manifest.csv")}
    for name,df in charts.items(): df.to_csv(CHARTS/f"{name}.csv",index=False)
    # Deterministic representative chart sample only; reported metrics use the full cohort.
    pred=pd.read_parquet(FORECASTING/"archived_validation_predictions.parquet")
    sample=pd.concat([g.sample(n=min(500,len(g)),random_state=42) for _,g in pred.groupby("model_name",sort=True)],ignore_index=True)
    sample[["record_id","grid_id","model_name","actual_LST_Celsius","predicted_LST_Celsius","signed_error_Celsius","forecast_horizon_hours","target_acquisition_time"]].to_csv(CHARTS/"actual_vs_predicted_sample.csv",index=False)
    edges=np.linspace(-18,18,73); residual=[]
    for name,g in pred.groupby("model_name",sort=True):
        hist,bins=np.histogram(g.signed_error_Celsius.dropna(),bins=edges)
        residual += [{"model_name":name,"bin_left_Celsius":float(bins[i]),"bin_right_Celsius":float(bins[i+1]),"count":int(hist[i])} for i in range(len(hist))]
    _write("charts/residual_distribution.json",{"bin_width_Celsius":0.5,"histogram_counts":residual})
    for src,dst in [(HISTORICAL/"lst_monthly_summary.csv","historical_lst_trends.csv"),(HISTORICAL/"vegetation_monthly_summary.csv","historical_vegetation_trends.csv"),(VEGETATION/"regional_summary.csv","regional_vegetation_comparison.csv"),(FORECASTING/"coverage_summary.csv","acquisition_coverage.csv")]:
        if src.exists(): pd.read_csv(src).to_csv(CHARTS/dst,index=False)
    _write("samples/model_comparison_sample.json",{"cohort":{"rows_per_model":20078,"acquisitions":7,"partition":"validation","test_used":False},"metrics":_records(cmp[cmp.model_name.isin(["historical_climatology","ridge_regression","xgboost"])][["model_name","MAE_Celsius","RMSE_Celsius","R2","bias_pred_minus_actual_Celsius","climatology_skill"]]),"note":"Climatology is best overall; Ridge is selected experimental ML; XGBoost has lowest row-level ML MAE."})
    reg_sample=reg[reg.region_name.eq("FRI")]
    _write("samples/region_summary_sample.json",{"region_name":"FRI","metrics":_records(reg_sample),"cohort":"Phase 2 validation"})
    return {"models":len(records),"trained_ml_models":sum(r["trained_ml_model"] for r in records),"feature_importance_rows":len(imp),"chart_exports":len(list(CHARTS.iterdir()))}

def prepare_overview(geometry_summary,forecast_summary,vegetation_summary,historical_summary):
    manifest=json.loads((ROOT/"data/final/DATASET_MANIFEST.json").read_text(encoding="utf-8"))
    spatial=json.loads((ROOT/"reports/spatial_asset_verification.json").read_text(encoding="utf-8"))
    cmp=_read("reports/ml_phase2/model_comparison.csv").set_index("model_name")
    phase=_read("reports/ml_phase2/phase1_vs_phase2_comparison.csv").set_index("model_name")
    cv=_read("reports/ml_phase2/cross_validation_summary.csv")
    test_result_path=REPORTS/"test_results.json"
    app_tests=json.loads(test_result_path.read_text(encoding="utf-8")) if test_result_path.exists() else {"status":"pending full suite run","passed":None,"failed":None,"skipped":None}
    summary={"project_name":"Urban Green Intelligence","app_data_version":APP_VERSION,"study_region_count":6,"unique_grid_cell_count":2400,"nominal_grid_resolution_m":100,
      "nominal_cell_area_m2":10000,"nominal_total_grid_area_km2":24.0,"authoritative_study_region_area_km2":spatial.get("total_region_area_km2"),
      "area_distinction":"24 km2 is nominal 100m grid area; source GEE polygons sum to 24.024 km2. `inside_fraction` records boundary-cell share.",
      "historical_LST_start_utc":historical_summary.get("first_acquisition_utc"),"historical_LST_end_utc":historical_summary.get("last_acquisition_utc"),
      "historical_vegetation_start_utc":vegetation_summary.get("first_date_utc"),"historical_vegetation_end_utc":vegetation_summary.get("last_date_utc"),
      "forecasting_record_count":147706,"train_records":94829,"validation_records":20078,"locked_test_record_count_from_manifest_metadata_only":32799,"training_acquisitions":21,"validation_acquisitions":7,
      "forecasting_method_count":6,"trained_ML_model_count":4,"forecast_horizons_hours":[24,48,72],"phase2_completed_configurations":int(cv.status.eq("completed").sum()),"phase2_temporal_folds":3,
      "existing_project_test_suite":{"passed":51,"failed":0,"skipped":0,"scope":"Phase 2 suite before Application Phase 1A tests were added"},
      "application_phase1a_test_suite":app_tests,
      "phase1_to_phase2_MAE_improvement_pct":{"linear_regression":float(phase.loc["linear_regression","percentage_MAE_improvement"]),"random_forest":float(phase.loc["random_forest","percentage_MAE_improvement"]),"xgboost":float(phase.loc["xgboost","percentage_MAE_improvement"])},
      "best_overall_validation_benchmark":{"model":"historical_climatology","validation_MAE_Celsius":float(cmp.loc["historical_climatology","MAE_Celsius"]),"cohort":"20,078 validation rows / seven acquisitions"},
      "recommended_experimental_ML_model":{"model":"ridge_regression","validation_MAE_Celsius":float(cmp.loc["ridge_regression","MAE_Celsius"]),"selection":"internal acquisition-balanced rolling-origin MAE"},
      "lowest_row_level_ML_validation_MAE":{"model":"xgboost","MAE_Celsius":float(cmp.loc["xgboost","MAE_Celsius"])},
      "test_status":"locked; test targets not parsed and no predictions/metrics created","geometry_status":"pending authenticated local geometry export",
      "application_data":{"archived_validation_prediction_rows":forecast_summary["rows"],"accepted_vegetation_observations":vegetation_summary["records"],"historical_cutoff_exclusive_utc":vegetation_summary["cutoff_exclusive"]},
      "data_manifest_version":manifest.get("dataset_version"),"limitations":["21 training and seven validation acquisitions","neighboring cells correlated; horizons share targets","limited summer/monsoon coverage","coarse weather forecasts","stale prior satellite inputs possible","source availability estimates","unequal acquisition coverage","final test evaluation pending","climatology beats ML on validation","no validated health-risk prediction","no causal cooling conclusion","not live forecasting"]}
    atomic_json(OVERVIEW/"dashboard_summary.json",clean_json_value(summary))
    return summary
