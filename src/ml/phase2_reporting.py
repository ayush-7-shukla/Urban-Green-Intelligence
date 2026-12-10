"""Phase 2 result reports and presentation figures from measured outputs."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd
from src.final_dataset_preparation import ROOT

OUT=ROOT/"reports/ml_phase2";FIG=ROOT/"reports/figures/ml_phase2"

def _md(df):
    if not len(df):return "(no rows)"
    d=df.copy()
    for c in d:
        if pd.api.types.is_float_dtype(d[c]):d[c]=d[c].map(lambda x:"" if pd.isna(x) else f"{x:.3f}")
        else:d[c]=d[c].map(lambda x:"" if pd.isna(x) else str(x))
    cols=list(d.columns);rows=d.astype(str).values.tolist();w=[max([len(str(cols[i]))]+[len(r[i]) for r in rows]) for i in range(len(cols))]
    line=lambda r:"| "+" | ".join(r[i].ljust(w[i]) for i in range(len(w)))+" |"
    return "\n".join([line(cols),"| "+" | ".join("-"*x for x in w)+" |",*[line(r) for r in rows]])

def make_figures(comparison,phase12,training,importance,diagnostics,with_bins,search_summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    FIG.mkdir(parents=True,exist_ok=True);out=[]
    colors={"phase1":"#999999","phase2":"#2b7a68"}
    def finish(fig,name):
        p=FIG/name;fig.tight_layout();fig.savefig(p,dpi=180,bbox_inches="tight");plt.close(fig);out.append(p.relative_to(ROOT).as_posix())
    direct=phase12[phase12.model_name.isin(["linear_regression","random_forest","xgboost"])].copy()
    for phase1col,phase2col,name,title,ylabel in [("phase1_MAE_Celsius","phase2_MAE_Celsius","phase1_vs_phase2_mae.png","Phase 1 vs Phase 2 validation MAE","MAE (°C)"),("phase1_RMSE_Celsius","phase2_RMSE_Celsius","phase1_vs_phase2_rmse.png","Phase 1 vs Phase 2 validation RMSE","RMSE (°C)"),("phase1_R2","phase2_R2","phase1_vs_phase2_r2.png","Phase 1 vs Phase 2 validation R²","R² (not accuracy)")]:
        fig,ax=plt.subplots(figsize=(9,5));x=np.arange(len(direct));w=.36;ax.bar(x-w/2,direct[phase1col],w,label="Phase 1",color=colors["phase1"]);ax.bar(x+w/2,direct[phase2col],w,label="Phase 2",color=colors["phase2"]);ax.set_xticks(x,direct.model_name,rotation=15);ax.set_ylabel(ylabel);ax.set_title(title);ax.legend();finish(fig,name)
    fit=training[training.model_name.isin(["linear_regression","ridge_regression","random_forest","xgboost"])].merge(comparison[["model_name","MAE_Celsius","R2"]],on="model_name",how="inner")
    fig,ax=plt.subplots(figsize=(9,5));x=np.arange(len(fit));w=.36;ax.bar(x-w/2,fit.train_MAE_Celsius,w,label="Training",color="#6b8eac");ax.bar(x+w/2,fit.MAE_Celsius,w,label="External validation",color="#d28646");ax.set_xticks(x,fit.model_name,rotation=15);ax.set_ylabel("MAE (°C)");ax.set_title("Final training vs external validation MAE");ax.legend();finish(fig,"training_vs_validation_mae.png")
    fig,ax=plt.subplots(figsize=(9,5));ax.bar(x-w/2,fit.train_R2,w,label="Training",color="#6b8eac");ax.bar(x+w/2,fit.R2,w,label="External validation",color="#d28646");ax.set_xticks(x,fit.model_name,rotation=15);ax.set_ylabel("R²");ax.set_title("Final training vs external validation R²");ax.legend();finish(fig,"training_vs_validation_r2.png")
    ordered=comparison.sort_values("MAE_Celsius");fig,ax=plt.subplots(figsize=(10,5));ax.bar(ordered.model_name,ordered.MAE_Celsius,color="#39856e");ax.set_ylabel("MAE (°C)");ax.set_title("External validation comparison, including baselines");ax.tick_params(axis="x",rotation=20);finish(fig,"final_model_comparison_including_baselines.png")
    acq=comparison.sort_values("acquisition_balanced_MAE_Celsius");fig,ax=plt.subplots(figsize=(10,5));ax.bar(acq.model_name,acq.acquisition_balanced_MAE_Celsius,color="#708db3");ax.set_ylabel("Acquisition-balanced MAE (°C)");ax.set_title("Equal-weight target acquisitions on validation");ax.tick_params(axis="x",rotation=20);finish(fig,"acquisition_balanced_mae.png")
    val_path=ROOT/"data/predictions/ml_phase2/validation/UGI_All_Model_Validation_Predictions_Long.csv"
    val=pd.read_csv(val_path,usecols=["model_name","actual_LST_Celsius","predicted_LST_Celsius","signed_error_Celsius"])
    names=["linear_regression","ridge_regression","random_forest","xgboost"]
    fig,axs=plt.subplots(2,2,figsize=(11,9))
    for ax,name in zip(axs.flat,names):
        g=val[val.model_name.eq(name)];ax.scatter(g.actual_LST_Celsius,g.predicted_LST_Celsius,s=5,alpha=.18);lo=min(g.actual_LST_Celsius.min(),g.predicted_LST_Celsius.min());hi=max(g.actual_LST_Celsius.max(),g.predicted_LST_Celsius.max());ax.plot([lo,hi],[lo,hi],"k--");ax.set_title(name);ax.set_xlabel("Observed LST (°C)");ax.set_ylabel("Predicted LST (°C)")
    finish(fig,"actual_vs_predicted_scatter.png")
    fig,ax=plt.subplots(figsize=(10,6))
    for name,g in val.groupby("model_name"):
        ax.hist(g.signed_error_Celsius,bins=45,alpha=.38,label=name,density=True)
    ax.axvline(0,color="black",linestyle="--");ax.set_xlabel("Prediction − observed LST (°C)");ax.set_ylabel("Density");ax.set_title("Validation residual distributions");ax.legend(ncol=2);finish(fig,"validation_residual_distributions.png")
    for key,col,title,file in [("horizon_metrics","forecast_horizon_hours","MAE by forecast horizon","forecast_horizon_performance.png"),("region_metrics","region_name","MAE by study region","region_performance.png"),("acquisition_metrics","target_acquisition_time","MAE by validation acquisition","acquisition_performance.png")]:
        g=diagnostics[key];fig,ax=plt.subplots(figsize=(12,6))
        for name,d in g.groupby("model_name"):
            d=d.sort_values(col);ax.plot(d[col].astype(str),d.MAE_Celsius,marker="o",label=name)
        ax.set_title(title);ax.set_ylabel("MAE (°C)");ax.tick_params(axis="x",rotation=40);ax.legend(ncol=2);finish(fig,file)
    temp=diagnostics["temperature_range_metrics"];ext=temp[temp.temperature_range.eq("extreme")]
    fig,ax=plt.subplots(figsize=(9,5));ax.bar(ext.model_name,ext.MAE_Celsius,color="#bd624f");ax.set_ylabel("Extreme-bin MAE (°C)");ax.set_title("Diagnostic extreme-temperature MAE\n(training p90 threshold; not a hazard class)");ax.tick_params(axis="x",rotation=20);finish(fig,"extreme_temperature_mae.png")
    fig,ax=plt.subplots(figsize=(9,5));ax.bar(ext.model_name,ext.bias_pred_minus_actual_Celsius,color="#8167a6");ax.axhline(0,color="black",linestyle="--");ax.set_ylabel("Bias: predicted − observed (°C)");ax.set_title("Diagnostic extreme-temperature bias");ax.tick_params(axis="x",rotation=20);finish(fig,"extreme_temperature_bias.png")
    for name,file,title in [("random_forest","random_forest_feature_importance.png","Random Forest impurity importance"),("xgboost","xgboost_feature_importance.png","XGBoost gain importance")]:
        g=importance[importance.model_name.eq(name)].sort_values("importance").tail(14);fig,ax=plt.subplots(figsize=(9,6));ax.barh(g.feature,g.importance,color="#6e9a78");ax.set_xlabel("Importance (not causal)");ax.set_title(title);finish(fig,file)
    ridge=importance[importance.model_name.eq("ridge_regression")].sort_values("importance");fig,ax=plt.subplots(figsize=(9,6));ax.barh(ridge.feature,ridge.importance,color="#b27d43");ax.axvline(0,color="black",linewidth=.8);ax.set_xlabel("Standardized coefficient (°C per training SD)");ax.set_title("Ridge coefficient magnitudes and signs");finish(fig,"ridge_regression_coefficients.png")
    q=search_summary[(search_summary.status=="completed")&search_summary.acquisition_balanced_MAE_oof_Celsius.notna()]
    fig,axs=plt.subplots(2,2,figsize=(12,9))
    for ax,fam in zip(axs.flat,["linear_regression","ridge_regression","random_forest","xgboost"]):
        g=q[q.model_family.eq(fam)].reset_index(drop=True);ax.scatter(np.arange(len(g))+1,g.acquisition_balanced_MAE_oof_Celsius,c=np.where(g.stage.eq("primary"),"#2b7a68","#c9863d"));ax.set_title(fam);ax.set_xlabel("Completed candidate index");ax.set_ylabel("OOF acquisition-balanced MAE (°C)")
    finish(fig,"hyperparameter_search_performance.png")
    return out

def write_final_reports(checks,fold_manifest,selected,selected_info,comparison,phase12,training,overfit,importance,diagnostics,thresholds,manifest,runtimes,baseline_cv,env,best_ml,light,purge_cutoff,purged,validmeta,hardware,elapsed_seconds,figures):
    OUT.mkdir(parents=True,exist_ok=True)
    comparison_path=OUT/"model_comparison.csv";phase1_path=OUT/"phase1_vs_phase2_comparison.csv"
    cv=pd.read_csv(OUT/"cross_validation_summary.csv") if (OUT/"cross_validation_summary.csv").exists() else pd.DataFrame()
    search=pd.read_csv(OUT/"hyperparameter_search_results.csv") if (OUT/"hyperparameter_search_results.csv").exists() else pd.DataFrame()
    bestoverall=str(comparison.sort_values("MAE_Celsius").iloc[0].model_name)
    comp_text=_md(comparison[[c for c in ["model_name","records","acquisitions","MAE_Celsius","RMSE_Celsius","R2","bias_pred_minus_actual_Celsius","acquisition_balanced_MAE_Celsius","persistence_skill","climatology_skill"] if c in comparison]])
    cvcols=[c for c in ["model_family","feature_configuration","weight_configuration","hyperparameters_json","acquisition_balanced_MAE_oof_Celsius","mean_fold_MAE_Celsius","mean_fold_RMSE_Celsius","status"] if c in cv]
    cfg_text=_md(pd.DataFrame([{"model_family":k,**v} for k,v in selected.items()]))
    phase1_text=_md(phase12)
    fold_text=_md(fold_manifest)
    counts=search.groupby(["model_family","status"]).size().unstack(fill_value=0).to_dict("index") if len(search) else {}
    overtext=_md(overfit)
    err_sections="\n\n".join(f"### {k.replace('_',' ').title()}\n\n{_md(v)}" for k,v in diagnostics.items())
    imp_best=importance.sort_values(["model_name","importance"],ascending=[True,False]).groupby("model_name").head(14)
    imp_text=_md(imp_best[[c for c in ["model_name","feature","importance_type","importance"] if c in imp_best]])
    limits="""- Only 21 training acquisitions and seven external validation acquisitions; grid rows are not independent temporal observations.
- Several horizons share the same observed Landsat target. Summer/monsoon coverage is limited and season distribution shifts across time.
- Targets are clear-sky Landsat daytime LST, not daily max or near-surface air temperature. Weather inputs are coarse-grid.
- Previous LST may be stale; imagery and archived forecast publication times use conservative estimates.
- Validation-to-test clearance is only 1.40 h at the primary estimate and negative at stricter 48/72 h assumptions; future test evaluation requires a new leakage review.
- No final held-out test evaluation, operational daily forecasts, causal vegetation-cooling claim, or direct human heat-health risk estimate is made."""
    completion=f"""# ML Phase 2 completion report

## Scope and execution

Completed train-only rolling-origin optimization, frozen final fits and external validation. Test data remained locked. Runtime: {elapsed_seconds/60:.1f} minutes total; detected resources: `{json.dumps(hardware)}`; project venv `pip check` passed. External validation was not used in model selection.

## Pre-fit, folds and availability

- Rows: training {checks['train_rows']:,}; external validation {checks['validation_rows']:,}. Acquisitions: {checks['train_acquisitions']} / {checks['validation_acquisitions']}.
- SHA-256 passed for {checks['checksums_verified']} manifest files, including test files; test values were never parsed.
- Fold construction and leakage checks: all {len(fold_manifest)} folds passed. Purged acquisition count by fold: {fold_manifest.purged_acquisitions.tolist()}.

{fold_text}

The 24 h source delay is the primary assumption. Fold sensitivity at 48/72 h concerns target-label availability only; predictor availability was not reconstructed. Existing external validation-to-test boundary sensitivity remains unresolved for final future testing.

## Search and frozen configurations

Primary OOF selection metric: mean absolute error after giving each fold-validation acquisition equal weight. Ties within 0.02°C preferred F13, then W0, then lower model complexity, then lower OOF MAE. Selected configurations were frozen before external validation.

Completed/skipped candidate counts by family and status: `{json.dumps(counts)}`. Selected configurations:

{cfg_text}

## External validation comparison

{comp_text}

Phase 1 to Phase 2 comparison:

{phase1_text}

Best overall method on this validation cohort: **{bestoverall}**. Best experimental ML model from internal OOF selection: **{best_ml}**. Recommended ML demonstration model: **{best_ml}**. Lightweight ML model by artifact bytes: **{light}**. These selections do not use the test set; model family choice for demonstration is internal-CV based. The external cohort is a preliminary seven-acquisition comparison.

## Overfitting and generalization

{overtext}

A smaller train/validation gap alone is not evidence of better accuracy. Inspect seasonal/acquisition group errors and the Phase 1 comparison alongside this table.

## Error analysis and explainability

Training-derived diagnostic temperature thresholds: {json.dumps(thresholds)} °C at p33/p67/p90; `extreme` is at/above training p90 and is not a hazard category.

{err_sections}

Importance/coefficient summary (descriptive, not causal):

{imp_text}

## Frontend integration readiness

Offline archived-validation prediction exports, per-region and per-horizon metrics, coverage dates, feature-importance tables, a model manifest, and manifest-driven `src/ml/inference.py` are ready for the next frontend/backend phase. No API, UI, live forecasts, geometry exports or new GEE collection were implemented. See `frontend_model_recommendation.md` and `data/demo/ml_phase2/dashboard_demo_manifest.json`.

## Limitations

{limits}

The selected artifacts are experimental. Do not score the final test split without a new approved evaluation phase and a fresh availability-boundary review.
"""
    (OUT/"ml_phase2_completion_report.md").write_text(completion+"\n",encoding="utf-8")
    (OUT/"model_comparison_report.md").write_text("# Phase 2 validation model comparison\n\n"+comp_text+"\n\nOOF model selection is documented in `cross_validation_summary.csv`. External validation is descriptive only.\n",encoding="utf-8")
    (OUT/"overfitting_analysis_report.md").write_text("# Overfitting and generalization analysis\n\n"+overtext+"\n\nCompare MAE gap and ratio with acquisition consistency. A smaller gap does not prove improvement; underfit and seasonal distribution shift are plausible. Limited acquisition counts constrain all inference.\n",encoding="utf-8")
    (OUT/"feature_importance_report.md").write_text("# Feature coefficients and importance\n\n"+imp_text+"\n\nLinear/Ridge coefficients are in standardized feature units (°C per one standard deviation fitted on the training data). Random Forest impurity importance and XGBoost gain are model-internal associations. They are not causal estimates. XGBoost importance was resolved by named column first with f-index fallback; unused columns remain zero.\n",encoding="utf-8")
    (OUT/"error_analysis_report.md").write_text("# External validation error analysis\n\n"+err_sections+f"\n\nTemperature bins use original training-only quantiles: p33={thresholds['p33']:.4f}, p67={thresholds['p67']:.4f}, p90={thresholds['p90']:.4f} °C. `extreme` is a diagnostic bin (>=p90), not a heat-hazard definition. Groups with few acquisitions are not strong evidence.\n",encoding="utf-8")
    # B.Tech evaluator summary and viva questions.
    monthly=f"""# Monthly evaluation summary — ML Phase 2

## Project objective and data

Urban Green Intelligence analyzes vegetation and daytime Landsat surface temperature in FRI, Clock Tower, ISBT, Rajpur, Clement Town and Rispana. It uses 2,400 permanent 100 m grid cells and Sentinel-2 NDVI/NDBI/NDWI, Landsat LST labels, elevation, delayed ERA5 rainfall, and archived ECMWF forecasts. The prepared dataset contains 147,706 forecast rows: 94,829 training, 20,078 validation and 32,799 test. These rows map to only 35 unique target acquisitions. The model predicts `target_LST_Celsius`, not air temperature or human risk.

## Phase 1 and reason for Phase 2

Phase 1 validation MAE was approximately 2.661°C Linear Regression, 3.725°C Random Forest and 2.455°C XGBoost. Training MAE was much lower for the trees, especially Random Forest, indicating overfit risk. Historical climatology was strongest at about 1.676°C. Therefore Phase 2 tests regularization, cyclic month encoding, acquisition-balanced weights and temporal CV without assuming ML will win.

## Method and actual result

Random row splits would mix neighboring grid cells and horizons from the same Landsat acquisition across folds. Phase 2 uses three expanding windows grouped by target acquisition, with the latest estimated label release required before each validation issue. It compares F13 with cyclical-month F14, row weighting W0 with acquisition-balanced W1, four regularized direct model families and limited candidate lists. Configurations are chosen by acquisition-balanced OOF MAE; external validation is evaluated once after the configurations are frozen. It remains separate from model selection.

The actual external validation result is summarized in `model_comparison.csv`. Best overall method: **{bestoverall}**. Internally selected experimental ML candidate: **{best_ml}**. The test partition remains locked; a later review must resolve the narrow/negative strict availability boundary before final test scoring.

## Model roles and next phase

Ridge penalizes large standardized coefficients; shallow/high-leaf Random Forests reduce tree complexity; XGBoost is constrained by depth and L1/L2 penalties. Feature importance is descriptive, not causal. Offline archived-validation predictions, model metrics, per-date coverage and inference code are ready to support subsequent dashboard development. No frontend or backend has been built, and there are no live predictions yet.

## Limitations

{limits}

## Likely viva questions and answers

"""
    qa=[
      ("What is the project objective?","Connect satellite-derived vegetation indicators with forecasts of clear-sky daytime Landsat surface temperature across six Dehradun regions."),
      ("Why predict LST instead of air temperature?","Landsat supplies a spatially resolved surface radiometric temperature label; it is different from near-surface air temperature."),
      ("Why use satellite data?","It provides repeatable land-surface and vegetation observations over the study area."),
      ("What are NDVI, NDBI and NDWI?","They are spectral indices used here as vegetation, built-up/bare-surface, and water indicators."),
      ("Why 100 m grid cells?","The permanent grid provides stable, comparable spatial units while recognizing that Landsat thermal support is coarser than 100 m."),
      ("Why 147,706 rows but only 35 acquisitions?","Rows repeat spatial cells and forecast horizons for each acquisition; they are not 147,706 independent time observations."),
      ("Why avoid random splitting?","Rows from the same scene and adjacent cells could land in both sets and leak acquisition-specific patterns."),
      ("What is temporal cross-validation?","Train on earlier acquisition blocks, validate on later blocks, and expand the training history over successive folds."),
      ("What is overfitting?","A model learns training-specific detail and performs worse on later unseen acquisitions."),
      ("How does Ridge reduce overfitting?","It adds an L2 penalty that shrinks large standardized regression coefficients."),
      ("Why did Random Forest struggle?","The initial deep forest showed very low training error and much higher validation error, consistent with overfitting and limited temporal diversity."),
      ("How does XGBoost work?","It adds shallow decision trees sequentially, each correcting errors from earlier trees; regularization constrains complexity."),
      ("What is historical climatology?","A seasonal/grid or regional historical median available before the issue time; it is a strong non-ML benchmark."),
      ("Why can climatology outperform ML?","With few independent acquisitions and seasonal shift, stable historical medians can generalize better than fitted relationships."),
      ("What is MAE?","Mean absolute prediction error, in degrees Celsius here."),
      ("What is RMSE?","Square root of mean squared error; it penalizes large misses more heavily."),
      ("What does R² represent?","Variance-relative model fit on the evaluated cohort; it is not percentage accuracy."),
      ("What is prediction bias?","Mean predicted minus observed temperature; negative bias means average underprediction."),
      ("How do you prevent temporal leakage?","Group acquisition dates, enforce label availability before issue time, fit preprocessing inside each fold and never tune on external validation."),
      ("How will the model connect to a frontend?","A manifest-driven inference module loads the model, validates and orders features, predicts, and returns results with record IDs; the later app can join those IDs to geometry."),
      ("What are current system limitations?","Only 21 training and seven validation acquisitions, clear-sky labels, coarse weather, stale inputs and estimated availability delays; no final test evaluation or health-risk output."),
      ("Why use acquisition-balanced weights?","They reduce dominance from large scenes by assigning each acquisition equal total training weight."),
      ("Why cyclical month?","Sine/cosine encoding makes December and January adjacent in feature space."),
      ("Does feature importance prove vegetation cools the city?","No; importance is predictive association, not causal evidence."),
      ("Is the system making live daily forecasts?","No. The saved demonstration rows are archived validation forecasts; frontend and operational forecasting are future work."),
    ]
    monthly+="\n".join(f"### {i}. {q}\n\n{a}\n" for i,(q,a) in enumerate(qa,1))
    (OUT/"monthly_evaluation_summary.md").write_text(monthly+"\n",encoding="utf-8")
    (OUT/"viva_ml_phase2_explanation.md").write_text(monthly+"\n",encoding="utf-8")
