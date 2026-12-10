"""Read-only repositories for the verified Phase 1A app package."""
from __future__ import annotations
import json, logging
from functools import lru_cache
from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from .config import Settings, settings
from .errors import APIError, unavailable
from src.heat_risk.classifier import thresholds_from_manifest

log=logging.getLogger(__name__)

APP_FILES={
    "summary":"overview/dashboard_summary.json", "region_catalog":"geometry/region_catalog.json",
    "regions":"geometry/study_regions.geojson", "grid":"geometry/grid_100m.geojson",
    "availability":"forecasting/availability_matrix.json", "predictions":"forecasting/archived_validation_predictions.parquet",
    "vegetation_dates":"vegetation/available_dates.json", "vegetation_summary":"vegetation/regional_summary.parquet",
    "lst_acquisition":"historical/lst_acquisition_summary.parquet", "lst_monthly":"historical/lst_monthly_summary.parquet",
    "lst_yearly":"historical/lst_yearly_summary.parquet", "lst_seasonal":"historical/lst_seasonal_summary.parquet",
    "veg_acquisition":"historical/vegetation_acquisition_summary.parquet", "veg_monthly":"historical/vegetation_monthly_summary.parquet",
    "veg_yearly":"historical/vegetation_yearly_summary.parquet", "veg_seasonal":"historical/vegetation_seasonal_summary.parquet",
    "registry":"models/model_registry.json", "comparison":"models/model_comparison.json",
    "phase_comparison":"models/phase1_vs_phase2.json", "features":"models/feature_importance.json",
    "region_metrics":"models/region_metrics.json", "horizon_metrics":"models/horizon_metrics.json",
    "acquisition_metrics":"models/acquisition_metrics.json", "temporal_cv":"models/temporal_cv_summary.json",
    "train_validation_metrics":"models/training_validation_metrics.json",
}
REGIONS={"fri":"FRI","clock_tower":"Clock Tower","isbt":"ISBT","rajpur":"Rajpur","clement_town":"Clement Town","rispana":"Rispana"}
INDEXES={"NDVI":"vegetation greenness indicator","NDBI":"built-up/bare-surface spectral indicator, not building coverage","NDWI":"green–NIR surface-water spectral indicator, not direct soil moisture"}
FORECAST_DISPLAY={"historical_climatology":"Historical climatology","persistence":"Persistence","linear_regression":"Linear Regression","ridge_regression":"Ridge Regression","random_forest":"Random Forest","xgboost":"XGBoost"}


class DataStore:
    def __init__(self, config: Settings=settings):
        self.config=config
        self.started_at=pd.Timestamp.now(tz="UTC")
        self.manifest:dict|None=None
        self.startup_result:dict={"status":"not_started"}
        self._json_cache={}

    def path(self,key_or_rel:str)->Path:
        rel=APP_FILES.get(key_or_rel,key_or_rel)
        p=(self.config.app_data_root/rel).resolve()
        if not p.is_relative_to(self.config.app_data_root.resolve()):
            raise APIError(404,"ARTIFACT_NOT_FOUND","The requested application artifact is unavailable.")
        return p

    def read_json(self,key_or_rel:str):
        p=self.path(key_or_rel)
        if not p.exists(): raise unavailable("ARTIFACT_UNAVAILABLE",f"Required application data is unavailable: {key_or_rel}.")
        if key_or_rel not in self._json_cache:
            try: self._json_cache[key_or_rel]=json.loads(p.read_text(encoding="utf-8"))
            except Exception as exc:
                log.exception("Corrupt JSON artifact %s",key_or_rel)
                raise unavailable("ARTIFACT_INVALID",f"Application artifact could not be read: {key_or_rel}.") from exc
        return self._json_cache[key_or_rel]

    def startup_check(self)->dict:
        required=["summary","region_catalog","regions","grid","availability","predictions","vegetation_dates","registry","comparison","features","lst_acquisition","veg_acquisition"]
        missing=[]
        try:
            if not self.config.manifest_path.exists(): missing.append("APP_DATA_MANIFEST.json")
            else:
                self.manifest=json.loads(self.config.manifest_path.read_text(encoding="utf-8"))
                if self.manifest.get("artifact_count")!=len(self.manifest.get("artifacts",[])): missing.append("manifest schema")
            missing.extend(k for k in required if not self.path(k).is_file())
            heat_manifest_path=self.config.heat_risk_root/"classification_manifest.json"
            heat_predictions_path=self.config.heat_risk_root/"archived_validation_classifications.parquet"
            if not heat_manifest_path.is_file(): missing.append("heat-risk thresholds")
            if not heat_predictions_path.is_file(): missing.append("heat-risk validation classifications")
            if not missing:
                summary=self.read_json("summary"); regions=self.read_json("region_catalog"); av=self.read_json("availability")
                registry=self.read_json("registry"); combo=av.get("combinations",[])
                if int(summary.get("study_region_count",0))!=6 or int(regions.get("count",0))!=6: missing.append("region metadata")
                if int(summary.get("unique_grid_cell_count",0))!=2400: missing.append("grid metadata")
                if not combo or not registry.get("models"): missing.append("forecast/model metadata")
                # Validate small Parquet schemas only; no model or historical partition is loaded.
                pred_cols=pq.ParquetFile(self.path("predictions")).schema.names
                if not {"record_id","grid_id","model_name","target_acquisition_time","forecast_issue_time","predicted_LST_Celsius","actual_LST_Celsius"}.issubset(pred_cols): missing.append("forecast schema")
                if heat_manifest_path.is_file() and heat_predictions_path.is_file():
                    heat_manifest=json.loads(heat_manifest_path.read_text(encoding="utf-8"))
                    thresholds_from_manifest(heat_manifest)
                    eval_manifest_path=self.config.project_root/"reports/heat_risk_v1/classification_evaluation_manifest.json"
                    if not eval_manifest_path.is_file(): missing.append("heat-risk evaluation manifest")
                    else:
                        eval_manifest=json.loads(eval_manifest_path.read_text(encoding="utf-8"))
                        if eval_manifest.get("held_out_test_accessed") is not False: missing.append("heat-risk test-isolation metadata")
                        if int(eval_manifest.get("record_count",-1)) != pq.ParquetFile(heat_predictions_path).metadata.num_rows: missing.append("heat-risk classification row count")
                    heat_cols=pq.ParquetFile(heat_predictions_path).schema.names
                    if not {"record_id","grid_id","model_name","target_acquisition_time","forecast_issue_time","forecast_horizon_hours","season","predicted_category","observed_category","classification_status","p50_celsius","p90_celsius"}.issubset(heat_cols): missing.append("heat-risk classification schema")
            status="ready" if not missing else "not_ready"
            self.startup_result={"status":status,"manifest_available":self.config.manifest_path.is_file(),
                "required_artifacts_available":not any(x for x in missing if x in required),"missing_requirements":missing,
                "geometry_available":self.path("regions").is_file() and self.path("grid").is_file(),
                "forecast_available":self.path("predictions").is_file(),"vegetation_available":self.path("vegetation_dates").is_file(),
                "historical_available":self.path("lst_acquisition").is_file() and self.path("veg_acquisition").is_file(),
                "heat_risk_available":heat_predictions_path.is_file() and heat_manifest_path.is_file(),
                "model_analytics_available":self.path("comparison").is_file() and self.path("features").is_file(),
                "inference_artifacts_available":self.inference_artifacts_available(),"manifest_artifact_count":(self.manifest or {}).get("artifact_count")}
        except Exception as exc:
            log.exception("Backend startup data check failed")
            self.startup_result={"status":"not_ready","manifest_available":self.config.manifest_path.is_file(),
                "required_artifacts_available":False,"missing_requirements":["artifact metadata could not be validated"],
                "geometry_available":False,"forecast_available":False,"vegetation_available":False,
                "historical_available":False,"heat_risk_available":False,"model_analytics_available":False,"inference_artifacts_available":False}
        return self.startup_result

    def inference_artifacts_available(self):
        p=self.config.project_root/"models/ml_phase2_v1/model_manifest.json"
        if not p.is_file(): return False
        try:
            manifest=json.loads(p.read_text(encoding="utf-8"))
            trained={"linear_regression","ridge_regression","random_forest","xgboost"}
            entries=manifest.get("models",{})
            return trained.issubset(entries) and all((self.config.project_root/entries[k]["artifact_path"]).is_file() for k in trained)
        except Exception: return False

    @property
    def regions(self): return self.read_json("region_catalog").get("regions",[])

    def normalize_region(self,value:str)->dict:
        key=value.strip().lower().replace(" ","_")
        if key not in REGIONS: raise APIError(404,"UNKNOWN_REGION","The requested study region is not in the verified region catalog.")
        name=REGIONS[key]
        for item in self.regions:
            if item.get("region_name")==name: return item
        raise unavailable("REGION_CATALOG_INVALID","Verified region metadata is unavailable.")

    @lru_cache(maxsize=2)
    def geometry(self,kind:str):
        if kind not in {"regions","grid"}: raise APIError(404,"UNKNOWN_GEOMETRY","The requested geometry collection is unknown.")
        p=self.path(kind)
        if not p.is_file(): raise unavailable("GEOMETRY_UNAVAILABLE","Authoritative geometry is unavailable.")
        return json.loads(p.read_text(encoding="utf-8"))

    @lru_cache(maxsize=6)
    def region_grid(self,slug:str):
        item=self.normalize_region(slug); p=self.path(item["region_geojson"])
        if not p.is_file(): raise unavailable("GEOMETRY_UNAVAILABLE","Authoritative region grid geometry is unavailable.")
        return json.loads(p.read_text(encoding="utf-8"))

    @lru_cache(maxsize=1)
    def prediction_frame(self):
        p=self.path("predictions")
        if not p.is_file(): raise unavailable("FORECAST_DATA_UNAVAILABLE","Archived validation forecasts are unavailable.")
        try:
            df=pd.read_parquet(p)
            for col in ["forecast_issue_time","target_acquisition_time","target_time"]:
                df[f"__{col}"]=pd.to_datetime(df[col],utc=True,errors="coerce")
            if df["__target_acquisition_time"].isna().any(): raise ValueError("invalid target timestamps")
            return df
        except Exception as exc:
            log.exception("Could not load archived validation table")
            raise unavailable("FORECAST_DATA_INVALID","Archived forecast data could not be validated.") from exc

    def availability_rows(self): return self.read_json("availability").get("combinations",[])

    @lru_cache(maxsize=1)
    def heat_risk_manifest(self):
        p=self.config.heat_risk_root/"classification_manifest.json"
        try:
            manifest=json.loads(p.read_text(encoding="utf-8"))
            thresholds_from_manifest(manifest)
            return manifest
        except Exception as exc:
            log.exception("Heat-risk threshold manifest unavailable or invalid")
            raise unavailable("HEAT_RISK_THRESHOLDS_INVALID","Frozen heat-risk thresholds could not be validated.") from exc

    @lru_cache(maxsize=1)
    def heat_risk_frame(self):
        p=self.config.heat_risk_root/"archived_validation_classifications.parquet"
        try:
            frame=pd.read_parquet(p)
            required={"record_id","grid_id","region_name","model_name","target_acquisition_time","forecast_issue_time",
              "forecast_horizon_hours","season","predicted_category","observed_category","classification_status","p50_celsius","p90_celsius"}
            if not required.issubset(frame.columns): raise ValueError("classification artifact schema is incomplete")
            if frame.duplicated(["model_name","record_id"]).any(): raise ValueError("model-record key is not unique")
            if frame.predicted_category.isna().any() or frame.observed_category.isna().any(): raise ValueError("category values may not be null; use no_data")
            for col in ["forecast_issue_time","target_acquisition_time"]:
                frame[f"__{col}"]=pd.to_datetime(frame[col],utc=True,errors="coerce")
            if frame[["__forecast_issue_time","__target_acquisition_time"]].isna().any().any(): raise ValueError("invalid forecast/acquisition timestamps")
            return frame
        except Exception as exc:
            log.exception("Heat-risk classification artifact invalid")
            raise unavailable("HEAT_RISK_DATA_INVALID","Archived heat-risk classifications could not be validated.") from exc

    def heat_risk_metrics(self,kind:str):
        names={"overall":"classification_metrics.csv","horizon":"classification_metrics_by_horizon.csv","region":"classification_metrics_by_region.csv","acquisition":"classification_metrics_by_acquisition.csv","acquisition_balanced":"classification_metrics_acquisition_balanced.csv"}
        if kind not in names: raise APIError(400,"INVALID_METRIC_SCOPE","Requested heat-risk metric scope is invalid.")
        p=self.config.project_root/"reports/heat_risk_v1"/names[kind]
        if not p.is_file(): raise unavailable("HEAT_RISK_METRICS_UNAVAILABLE","Heat-risk classification metrics are unavailable.")
        return pd.read_csv(p)

    def heat_risk_confusion(self):
        p=self.config.project_root/"reports/heat_risk_v1/classification_confusion_matrices.csv"
        if not p.is_file(): raise unavailable("HEAT_RISK_METRICS_UNAVAILABLE","Heat-risk confusion matrices are unavailable.")
        return pd.read_csv(p)

    def model_registry(self): return self.read_json("registry").get("models",[])

    def model(self,model_id:str):
        for item in self.model_registry():
            if item.get("model_id")==model_id: return item
        raise APIError(404,"UNKNOWN_MODEL","The requested model ID is not registered.")

    @lru_cache(maxsize=3)
    def vegetation_year(self,year:int):
        if year<2018 or year>2026: return pd.DataFrame()
        p=self.path(f"vegetation/grid_observations/sentinel2_observations_{year}.parquet")
        if not p.is_file(): return pd.DataFrame()
        df=pq.ParquetFile(p).read().to_pandas()
        df["observation_date"]=pd.to_datetime(df["observation_date"],utc=True,errors="coerce")
        return df.loc[df["quality_pass"].fillna(False)].copy()

    @lru_cache(maxsize=1)
    def vegetation_dates(self): return self.read_json("vegetation_dates").get("dates",[])

    @lru_cache(maxsize=8)
    def history_frame(self,dataset:str,frequency:str):
        allowed={
          "lst":{"acquisition":"lst_acquisition","monthly":"lst_monthly","yearly":"lst_yearly","seasonal":"lst_seasonal"},
          "vegetation":{"acquisition":"veg_acquisition","monthly":"veg_monthly","yearly":"veg_yearly","seasonal":"veg_seasonal"}}
        if dataset not in allowed or frequency not in allowed[dataset]: raise APIError(400,"INVALID_AGGREGATION","Frequency must be acquisition, monthly, yearly, or seasonal.")
        p=self.path(allowed[dataset][frequency])
        try: return pd.read_parquet(p)
        except Exception as exc:
            log.exception("Historical summary unavailable: %s",p.name)
            raise unavailable("HISTORICAL_DATA_UNAVAILABLE","The requested prepared historical summary is unavailable.") from exc

    def check_cutoff(self,value):
        cutoff=pd.Timestamp("2026-05-25T00:00:00Z")
        return pd.Timestamp(value).tz_convert("UTC") < cutoff

    def raw_path(self,rel:str)->Path:
        """Resolve only a path explicitly present in the trusted model manifest."""
        p=(self.config.project_root/rel).resolve()
        if not p.is_relative_to(self.config.model_root.resolve()):
            raise APIError(404,"ARTIFACT_NOT_FOUND","The requested trusted model artifact is unavailable.")
        return p

