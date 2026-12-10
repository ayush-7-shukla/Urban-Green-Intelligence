"""Build application-ready local datasets from frozen, non-test source artifacts."""
from __future__ import annotations
import json, time, math
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from src.app_data.common import *

PRED=ROOT/"data/predictions/ml_phase2/validation/UGI_All_Model_Validation_Predictions_Long.csv"
VAL=ROOT/"data/final/splits/UGI_Validation.parquet"
VAL_META=ROOT/"data/final/metadata/UGI_Validation_Metadata.parquet"
GRID=ROOT/"data/raw/grid/grid_metadata.parquet"
TEST_CUTOFF_FILE=ROOT/"data/final/splits/UGI_Split_Manifest.csv"


def _write_parquet(df:pd.DataFrame,path:Path):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.stem+".tmp.parquet")
    df.to_parquet(tmp,index=False,compression="zstd")
    tmp.replace(path)


def _safe_date(s):
    if pd.api.types.is_numeric_dtype(s): return pd.to_datetime(s,unit="ms",utc=True,errors="coerce")
    return pd.to_datetime(s,utc=True,errors="coerce")

def _read_annual_parquet(path:Path,columns=None):
    # These annual files live below `year=YYYY` folders and also contain a year column.
    # Read the file directly to avoid Hive partition discovery adding a duplicate field.
    return pq.ParquetFile(path).read(columns=columns).to_pandas()


def _cutoff():
    # Only the split date manifest is read; no locked test parquet, labels or IDs are opened.
    d=pd.read_csv(TEST_CUTOFF_FILE,usecols=["split","first_target"])
    first=pd.Timestamp(d.loc[d.split.eq("test"),"first_target"].iloc[0])
    # Use the start of the earliest test target's UTC calendar date so an observation
    # stored only as a date cannot fall before the timestamp but on the same test day.
    return first.tz_convert("UTC").floor("D")


def build_grid_catalog() -> dict:
    ensure_dirs(); started=time.perf_counter()
    grid=pd.read_parquet(GRID)
    grid["grid_id"]=grid.grid_id.astype(str); grid["region_name"]=grid.region_name.astype(str)
    if grid.grid_id.duplicated().any() or len(grid)!=2400: raise ValueError("Existing verified grid catalog must have 2400 unique grid IDs")
    if set(grid.region_name)!=set(REGIONS): raise ValueError("Grid region names do not match verified six-region list")
    # Elevation comes only from frozen train+validation features, grouped by stable record_id -> grid_id.
    elev_parts=[]
    for part,mp in [("Train","Train"),("Validation","Validation")]:
        feats=pd.read_parquet(ROOT/f"data/final/splits/UGI_{part}.parquet",columns=["record_id","elevation_m"])
        meta=pd.read_parquet(ROOT/f"data/final/metadata/UGI_{mp}_Metadata.parquet",columns=["record_id","grid_id"])
        joined=meta.merge(feats,on="record_id",validate="one_to_one")
        elev_parts.append(joined[["grid_id","elevation_m"]])
    elevations=pd.concat(elev_parts,ignore_index=True).groupby("grid_id",as_index=False).elevation_m.agg(["median","min","max"]).reset_index()
    if not elevations.empty and (elevations["max"]-elevations["min"]).max()>1e-5: raise ValueError("Static elevation varies within a grid ID in development records")
    elevations=elevations.rename(columns={"median":"elevation_m"})[["grid_id","elevation_m"]]
    # Fill any development-unseen grid elevations from accepted historical records strictly
    # before the date-only locked-test cutoff. Only ID, date and static elevation are read.
    cutoff=_cutoff()
    historical=[]
    for p in sorted((ROOT/"data/processed/historical/by_year").glob("year=*/historical_monitoring_*.parquet")):
        h=_read_annual_parquet(p,columns=["grid_id","observation_date","elevation_m"])
        h["observation_date"]=_safe_date(h.observation_date)
        h=h.loc[h.observation_date.lt(cutoff),["grid_id","elevation_m"]].dropna(subset=["elevation_m"])
        if not h.empty: historical.append(h)
    if historical:
        hist=pd.concat(historical,ignore_index=True).groupby("grid_id").elevation_m.agg(["median","min","max"]).reset_index()
        if (hist["max"]-hist["min"]).max()>1e-5: raise ValueError("Historical static elevation varies within grid ID")
        hist=hist.rename(columns={"median":"historical_elevation_m"})[["grid_id","historical_elevation_m"]]
        elevations=elevations.merge(hist,on="grid_id",how="outer",validate="one_to_one")
        elevations["elevation_m"]=elevations.elevation_m.fillna(elevations.historical_elevation_m)
        elevations=elevations[["grid_id","elevation_m"]]
    catalog=grid.merge(elevations,on="grid_id",how="left",validate="one_to_one")
    catalog["region_slug"]=catalog.region_name.map(slugify)
    catalog["grid_area_m2"]=pd.to_numeric(catalog.cell_area_m2,errors="coerce")
    catalog["nominal_cell_area_m2"]=pd.to_numeric(catalog.cell_size_m,errors="coerce")**2
    # Center-derived bounds are explicitly provisional until original polygons are exported.
    catalog["center_bbox_west"]=catalog.longitude
    catalog["center_bbox_east"]=catalog.longitude
    catalog["center_bbox_south"]=catalog.latitude
    catalog["center_bbox_north"]=catalog.latitude
    keep=[c for c in ["grid_id","region_id","region_name","region_slug","latitude","longitude","easting","northing","grid_column","grid_row","cell_size_m","grid_area_m2","nominal_cell_area_m2","inside_fraction","centre_inside","elevation_m","center_bbox_west","center_bbox_south","center_bbox_east","center_bbox_north"] if c in catalog]
    catalog=catalog[keep].sort_values("grid_id").reset_index(drop=True)
    _write_parquet(catalog,GEOMETRY/"grid_catalog.parquet");catalog.to_csv(GEOMETRY/"grid_catalog.csv",index=False)
    catalog.head(30).to_csv(SAMPLES/"grid_catalog_sample.csv",index=False)
    area_report=json.loads((ROOT/"reports/spatial_asset_verification.json").read_text(encoding="utf-8"))
    regrows=[]
    exported_regions=None
    region_geojson=GEOMETRY/"study_regions.geojson"
    if region_geojson.exists():
        exported_regions=json.loads(region_geojson.read_text(encoding="utf-8"))["features"]
    exported_by_name={}
    if exported_regions:
        for feature in exported_regions:
            props=feature.get("properties",{})
            name=props.get("region_name")
            if name:
                exported_by_name[name]=feature

    def feature_bbox(geometry):
        points=[]
        def visit(node):
            if isinstance(node,list) and node and isinstance(node[0],(int,float)):
                points.append((float(node[0]),float(node[1])))
            elif isinstance(node,list):
                for child in node: visit(child)
        visit((geometry or {}).get("coordinates",[]))
        if not points: return None
        return [min(x for x,y in points),min(y for x,y in points),max(x for x,y in points),max(y for x,y in points)]

    for name,g in catalog.groupby("region_name",sort=True):
        feature=exported_by_name.get(name)
        geometry_bbox=feature_bbox(feature.get("geometry")) if feature else None
        regrows.append({"region_name":name,"region_slug":slugify(name),"region_id":int(g.region_id.iloc[0]),"grid_cell_count":int(g.grid_id.nunique()),
          "center_latitude":float(g.latitude.mean()),"center_longitude":float(g.longitude.mean()),
          "center_bbox_wgs84":[float(g.longitude.min()),float(g.latitude.min()),float(g.longitude.max()),float(g.latitude.max())],
          "geometry_bbox_wgs84":geometry_bbox,
          "nominal_study_area_km2":float(g.cell_size_m.iloc[0]**2*g.grid_id.nunique()/1e6),
          "authoritative_region_area_km2":(feature.get("properties",{}).get("area_km2") if feature else area_report.get("region_area_km2",{}).get(name)),
          "region_geojson":f"geometry/regions/{slugify(name)}.geojson",
          "geometry_export_status":"exported_authoritative" if feature else "pending_authorized_export"})
    catalog_obj={"crs":"EPSG:4326 coordinates; projected properties EPSG:32644","count":len(regrows),"regions":regrows,
      "area_note":"Nominal area = 100 m × 100 m design cell area (10,000 m²) times cell count. `inside_fraction` estimates within-region share. `authoritative_region_area_km2` is copied from the source asset when polygons are exported; center extents and polygon geometry bounds are reported separately."}
    atomic_json(GEOMETRY/"region_catalog.json",catalog_obj)
    return {"rows":len(catalog),"unique_grid_ids":int(catalog.grid_id.nunique()),"counts_by_region":catalog.groupby("region_name").grid_id.nunique().to_dict(),
      "elevation_missing":int(catalog.elevation_m.isna().sum()),"area_checks":area_report.get("projected_geometry_area_stats_m2"),"seconds":time.perf_counter()-started}


def build_forecasts(catalog:pd.DataFrame|None=None) -> dict:
    ensure_dirs(); started=time.perf_counter()
    pred=pd.read_csv(PRED,dtype={"grid_id":"string"})
    val=pd.read_parquet(VAL)
    meta=pd.read_parquet(VAL_META,columns=["record_id","target_source_image_ids","target_valid_fraction","sentinel_observation_time","sentinel_available_at","previous_LST_observation_time","previous_LST_available_at","weather_model","weather_forecast_initialization_time","weather_forecast_valid_time","weather_forecast_available_at","rainfall_data_available_at","temporal_split"])
    if pred.record_id.isna().any() or pred.duplicated(["model_name","record_id"]).any(): raise ValueError("Prediction keys are missing/duplicated")
    if set(pred.model_name.unique())!=set(MODELS_ORDER): raise ValueError("Expected the six Phase 2 methods")
    counts=pred.groupby("model_name").record_id.nunique()
    if not counts.eq(20078).all() or len(pred)!=120468: raise ValueError("Validation predictions do not match the expected six-by-20,078 cohort")
    if not bool(pred.forecast_horizon_hours.isin(HORIZONS).all()): raise ValueError("Unexpected forecast horizon")
    feat_cols=["record_id","NDVI","NDBI","NDWI","elevation_m","previous_LST_Celsius","forecast_air_temperature","forecast_solar_radiation","forecast_cloud_cover","lagged_7day_rainfall_mm","month","target_LST_Celsius"]
    feat=val[feat_cols]
    if feat.record_id.duplicated().any(): raise ValueError("Validation feature IDs are not unique")
    full=pred.merge(feat,on="record_id",how="left",validate="many_to_one",suffixes=("","_feature"))
    full=full.merge(meta,on="record_id",how="left",validate="many_to_one")
    if full.NDVI.isna().any() or full.target_LST_Celsius.isna().any(): raise ValueError("Missing validation feature join")
    if not np.allclose(full.actual_LST_Celsius,full.target_LST_Celsius,rtol=0,atol=1e-12): raise ValueError("Prediction actual targets differ from validation feature mapping")
    if not np.allclose(full.signed_error_Celsius,full.predicted_LST_Celsius-full.actual_LST_Celsius,atol=1e-9): raise ValueError("Signed errors do not recompute")
    if not np.allclose(full.absolute_error_Celsius,np.abs(full.signed_error_Celsius),atol=1e-9): raise ValueError("Absolute errors do not recompute")
    if catalog is None: catalog=pd.read_parquet(GEOMETRY/"grid_catalog.parquet")
    full=full.merge(catalog[["grid_id","region_name","region_id","latitude","longitude","inside_fraction","elevation_m"]],on="grid_id",how="left",validate="many_to_one",suffixes=("","_catalog"))
    bad=full.region_name_catalog.notna() & full.region_name.ne(full.region_name_catalog)
    if bad.any(): raise ValueError("Prediction region differs from catalog for one or more grid IDs")
    if full.region_name_catalog.isna().any(): raise ValueError("Prediction grid IDs not found in authoritative metadata catalog")
    # Prefer source forecast features, keep canonical spatial identity; include no locked test data.
    full["application_mode"]="Archived validation forecast demonstration"
    full["actual_is_retrospective_outcome"]=True
    full=full.drop(columns=["target_LST_Celsius","region_name_catalog","region_id_catalog","latitude_catalog","longitude_catalog","inside_fraction_catalog","elevation_m_catalog"],errors="ignore")
    outcols=[c for c in ["record_id","grid_id","region_id","region_name","forecast_issue_time","target_acquisition_time","target_time","forecast_horizon_hours","model_name","model_version","actual_LST_Celsius","predicted_LST_Celsius","signed_error_Celsius","absolute_error_Celsius","LST_age_days","satellite_index_age_days","previous_LST_Celsius","NDVI","NDBI","NDWI","elevation_m","forecast_air_temperature","forecast_solar_radiation","forecast_cloud_cover","lagged_7day_rainfall_mm","month","target_source_image_ids","target_valid_fraction","sentinel_observation_time","sentinel_available_at","previous_LST_observation_time","previous_LST_available_at","weather_model","weather_forecast_initialization_time","weather_forecast_valid_time","weather_forecast_available_at","rainfall_data_available_at","temporal_split","application_mode","actual_is_retrospective_outcome"] if c in full]
    full=full[outcols].sort_values(["target_acquisition_time","forecast_horizon_hours","region_name","grid_id","model_name"]).reset_index(drop=True)
    _write_parquet(full,FORECASTING/"archived_validation_predictions.parquet")
    full.head(120).to_csv(SAMPLES/"forecast_sample.csv",index=False)
    full.head(2).to_json(SAMPLES/"forecast_rows_preview.json",orient="records",date_format="iso",indent=2)
    # Availability uses actual observed coverage and retains missing-cell counts (not zero-filled predictions).
    conf=["region_name","region_id","target_acquisition_time","forecast_issue_time","forecast_horizon_hours","model_name"]
    cov=full.groupby(conf,dropna=False,sort=True).agg(available_grid_cells=("grid_id","nunique"),rows=("record_id","count"),unique_record_ids=("record_id","nunique")).reset_index()
    cov["expected_grid_cells"]=400;cov["missing_grid_cells"]=(400-cov.available_grid_cells).clip(lower=0);cov["coverage_pct"]=100*cov.available_grid_cells/cov.expected_grid_cells
    cov["target_date_utc"]=pd.to_datetime(cov.target_acquisition_time,utc=True).dt.strftime("%Y-%m-%d")
    cov["target_date_asia_kolkata"]=pd.to_datetime(cov.target_acquisition_time,utc=True).dt.tz_convert("Asia/Kolkata").dt.strftime("%Y-%m-%d")
    cov.to_csv(FORECASTING/"coverage_summary.csv",index=False)
    matrix=cov.rename(columns={"region_name":"region","model_name":"model","target_acquisition_time":"target_acquisition_time_utc","forecast_issue_time":"forecast_issue_time_utc"}).to_dict("records")
    atomic_json(FORECASTING/"availability_matrix.json",{"mode":"Archived validation forecast demonstration","data_classification":"validation_outcomes","test_included":False,"expected_grid_cells_per_region":400,"combinations":clean_json_value(matrix)})
    avail={"mode":"Archived validation forecast demonstration","test_included":False,"timezone":"UTC","dates":[]}
    for dt,g in full.groupby("target_acquisition_time",sort=True):
        utc=pd.Timestamp(dt); local=utc.tz_convert("Asia/Kolkata")
        avail["dates"].append({"target_acquisition_time_utc":utc.isoformat(),"display_date_asia_kolkata":local.strftime("%Y-%m-%d"),"available_regions":sorted(g.region_name.unique()),"horizons_hours":sorted(map(int,g.forecast_horizon_hours.unique())),"models":sorted(g.model_name.unique()),"rows":int(len(g)),"unique_grid_cells":int(g.grid_id.nunique())})
    atomic_json(FORECASTING/"available_dates.json",avail)
    # Recommended demo is selected by coverage (max cells, then most recent), never by errors.
    d=cov.query("model_name == 'ridge_regression' and forecast_horizon_hours == 24").copy()
    best=d.sort_values(["available_grid_cells","target_acquisition_time"],ascending=[False,False]).iloc[0]
    scenario=full[(full.region_name.eq(best.region_name))&(full.target_acquisition_time.eq(best.target_acquisition_time))&(full.forecast_horizon_hours.eq(24))&(full.model_name.eq("ridge_regression"))]
    map_sample={"mode":"Archived validation forecast demonstration","region":best.region_name,"region_id":int(best.region_id),"model":"ridge_regression","forecast_horizon_hours":24,
      "target_acquisition_time_utc":pd.Timestamp(best.target_acquisition_time).isoformat(),"forecast_issue_time_utc":pd.Timestamp(best.forecast_issue_time).isoformat(),"total_grid_cells":400,
      "available_grid_cells":int(best.available_grid_cells),"missing_grid_cells":int(best.missing_grid_cells),"coverage_pct":float(best.coverage_pct),
      "geometry_join":"Join `cells[].grid_id` to the authoritative static grid_100m.geojson; export must run in the user's authenticated local Earth Engine environment.",
      "cells":scenario[["grid_id","actual_LST_Celsius","predicted_LST_Celsius","signed_error_Celsius","absolute_error_Celsius"]].to_dict("records")}
    atomic_json(SAMPLES/"map_response_sample.json",clean_json_value(map_sample))
    # Date/model/horizon/region-specific individual inspection row, highest coverage combo.
    sample=scenario.iloc[0].to_dict(); sample={k:clean_json_value(v) for k,v in sample.items()}
    atomic_json(SAMPLES/"grid_inspection_sample.json",{"mode":"Archived validation forecast demonstration","forecast":sample,
      "note":"Actual LST is a retrospective validation outcome and is never supplied as an inference feature."})
    summary={"mode":"Archived validation forecast demonstration","rows":len(full),"models":{k:int(v) for k,v in counts.items()},"dates":len(avail["dates"]),"horizons":sorted(map(int,full.forecast_horizon_hours.unique())),
      "region_counts":{k:int(v) for k,v in full.groupby("region_name").grid_id.nunique().items()},"recommended_coverage_based_combination":{"region":str(best.region_name),"target_acquisition_time_utc":pd.Timestamp(best.target_acquisition_time).isoformat(),"horizon_hours":24,"model":"ridge_regression","available_grid_cells":int(best.available_grid_cells),"coverage_pct":float(best.coverage_pct)},
      "unmatched_grid_ids":0,"duplicate_model_record_keys":int(full.duplicated(["model_name","record_id"]).sum()),"test_rows_included":False,"seconds":time.perf_counter()-started}
    return {"summary":summary,"predictions":full,"coverage":cov,"available_dates":avail,"default":map_sample}


def _aggregate_acquisition(frame:pd.DataFrame,value_cols:list[str],source:str,cutoff:pd.Timestamp):
    d=frame.copy()
    date_col="acquisition_time_utc" if "acquisition_time_utc" in d.columns else "observation_date"
    d["_time"]=_safe_date(d[date_col])
    d=d.loc[d._time.lt(cutoff)].copy()
    if "quality_pass" in d: d=d.loc[d.quality_pass.fillna(False).astype(bool)].copy()
    d["region_name"]=d.region_name.astype(str).str.replace("_"," ",regex=False)
    d["_date"]=d._time.dt.strftime("%Y-%m-%d")
    d["year"] = d._time.dt.year.astype(int); d["month"] = d._time.dt.month.astype(int)
    d["season"]=d.month.map({12:"winter",1:"winter",2:"winter",3:"spring",4:"spring",5:"spring",6:"summer",7:"summer",8:"summer",9:"autumn",10:"autumn",11:"autumn"})
    keys=["region_name","_time","_date","year","month","season"]
    agg={c:["mean","median","min","max","std"] for c in value_cols}
    acq=d.groupby(keys,dropna=False).agg(agg)
    acq.columns=[f"{c}_{s}" for c,s in acq.columns]
    acq=acq.reset_index().rename(columns={"_time":"acquisition_time_utc","_date":"observation_date"})
    counts=d.groupby(keys).agg(accepted_grid_cells=("grid_id","nunique"),accepted_rows=("grid_id","size"),valid_fraction_mean=("valid_fraction","mean") if "valid_fraction" in d else ("grid_id","size"))
    if "valid_fraction" not in d: counts=counts.drop(columns="valid_fraction_mean")
    counts=counts.reset_index().rename(columns={"_time":"acquisition_time_utc","_date":"observation_date"})
    acq=acq.merge(counts,on=keys if set(keys).issubset(acq.columns) else ["region_name","year","month","season"],how="left") if False else acq.merge(counts,on=["region_name","acquisition_time_utc","observation_date","year","month","season"],validate="one_to_one")
    acq["expected_grid_cells"]=400;acq["coverage_pct"]=100*acq.accepted_grid_cells/400;acq["source_dataset"]=source
    # Equal acquisition contribution to periods: summary stats are calculated from acquisition-level means.
    return d,acq


def _period_summary(acq:pd.DataFrame,value_cols:list[str],period:str):
    d=acq.copy()
    if period=="monthly": keys=["region_name","year","month"]
    elif period=="yearly": keys=["region_name","year"]
    elif period=="seasonal": keys=["region_name","year","season"]
    else: raise ValueError(period)
    records=[]
    for key,g in d.groupby(keys,sort=True):
        if not isinstance(key,tuple): key=(key,)
        rec=dict(zip(keys,key));rec["contributing_acquisitions"]=int(g.acquisition_time_utc.nunique());rec["mean_acquisition_grid_count"]=float(g.accepted_grid_cells.mean());rec["mean_spatial_coverage_pct"]=float(g.coverage_pct.mean())
        for c in value_cols:
            v=g[f"{c}_mean"].dropna(); rec[f"{c}_mean_equal_acquisition"]=float(v.mean()) if len(v) else np.nan
            rec[f"{c}_median_acquisition_mean"]=float(v.median()) if len(v) else np.nan
        records.append(rec)
    return pd.DataFrame(records)


def build_vegetation(cutoff:pd.Timestamp) -> dict:
    started=time.perf_counter(); outdir=VEGETATION/"grid_observations";outdir.mkdir(parents=True,exist_ok=True)
    files=sorted((ROOT/"data/processed/sentinel2/historical_by_year").glob("year=*/sentinel2_*_clean.parquet"))
    if len(files)!=9: raise FileNotFoundError(f"Expected nine annual accepted Sentinel-2 parquet partitions, found {len(files)}")
    aq=[]; dates=[]; count=0; first=last=None
    for p in files:
        d=_read_annual_parquet(p)
        d["grid_id"]=d.grid_id.astype(str);d["observation_date"]=pd.to_datetime(d.observation_date,utc=True,errors="coerce")
        d=d.loc[d.observation_date.lt(cutoff)&d.quality_pass.fillna(False)].copy()
        if d.empty: continue
        first=min(first,d.observation_date.min()) if first is not None else d.observation_date.min();last=max(last,d.observation_date.max()) if last is not None else d.observation_date.max()
        cols=[c for c in ["grid_id","region_id","region_name","latitude","longitude","observation_date","NDVI","NDBI","NDWI","valid_fraction","quality_pass","source_image_ids","granule_count","earliest_acquisition_ms","latest_acquisition_ms","earliest_generation_ms","latest_generation_ms","inside_fraction"] if c in d]
        app=d[cols].copy();app["data_mode"]="quality-controlled historical vegetation observation"
        _write_parquet(app,outdir/f"sentinel2_observations_{p.parent.name[-4:]}.parquet")
        count+=len(app);dates.append(app.observation_date.dt.strftime("%Y-%m-%d").nunique())
        _,s=_aggregate_acquisition(d,["NDVI","NDBI","NDWI"],"Sentinel-2 SR Harmonized accepted observations",cutoff);aq.append(s)
    acq=pd.concat(aq,ignore_index=True)
    _write_parquet(acq,HISTORICAL/"vegetation_acquisition_summary.parquet")
    monthly=_period_summary(acq,["NDVI","NDBI","NDWI"],"monthly");yearly=_period_summary(acq,["NDVI","NDBI","NDWI"],"yearly");seasonal=_period_summary(acq,["NDVI","NDBI","NDWI"],"seasonal")
    _write_parquet(monthly,HISTORICAL/"vegetation_monthly_summary.parquet");monthly.to_csv(HISTORICAL/"vegetation_monthly_summary.csv",index=False)
    _write_parquet(yearly,HISTORICAL/"vegetation_yearly_summary.parquet");yearly.to_csv(HISTORICAL/"vegetation_yearly_summary.csv",index=False)
    _write_parquet(seasonal,HISTORICAL/"vegetation_seasonal_summary.parquet");seasonal.to_csv(HISTORICAL/"vegetation_seasonal_summary.csv",index=False)
    # Regional per-acquisition summary also serves map date metadata.
    reg=acq.groupby("region_name").agg(acquisitions=("acquisition_time_utc","nunique"),average_observed_cells=("accepted_grid_cells","mean"),mean_NDVI=("NDVI_mean","mean"),median_NDVI=("NDVI_mean","median"),mean_NDBI=("NDBI_mean","mean"),median_NDBI=("NDBI_mean","median"),mean_NDWI=("NDWI_mean","mean"),median_NDWI=("NDWI_mean","median")).reset_index()
    _write_parquet(reg,VEGETATION/"regional_summary.parquet");reg.to_csv(VEGETATION/"regional_summary.csv",index=False)
    dateinfo=acq.groupby("observation_date",sort=True).agg(region_count=("region_name","nunique"),acquisition_region_rows=("region_name","size"),observed_grid_cells=("accepted_grid_cells","sum"),mean_valid_coverage=("coverage_pct","mean")).reset_index()
    atomic_json(VEGETATION/"available_dates.json",{"source":"accepted Sentinel-2 SR Harmonized observations","cutoff_exclusive_utc":cutoff.isoformat(),"test_isolation":"conservative cutoff before first locked test target acquisition; date-only split manifest used","dates":clean_json_value(dateinfo.to_dict("records"))})
    # Genuine sample: first sorted rows from the saved annual files.
    pieces=[]
    for f in sorted(outdir.glob("*.parquet")):
        pieces.append(pd.read_parquet(f).head(20))
    pd.concat(pieces,ignore_index=True).head(100).to_csv(SAMPLES/"vegetation_sample.csv",index=False)
    return {"records":count,"annual_files":len(list(outdir.glob("*.parquet"))),"acquisition_region_rows":len(acq),"first_date_utc":str(first),"last_date_utc":str(last),"unique_observation_dates":int(acq.observation_date.nunique()),"cutoff_exclusive":cutoff.isoformat(),"seconds":time.perf_counter()-started}


def build_historical_lst(cutoff:pd.Timestamp) -> dict:
    started=time.perf_counter();files=sorted((ROOT/"data/processed/landsat/historical_by_year").glob("year=*/landsat_*_clean.parquet"))
    if len(files)!=9: raise FileNotFoundError(f"Expected nine annual Landsat partitions, found {len(files)}")
    chunks=[]
    for p in files:
        d=_read_annual_parquet(p,columns=["grid_id","region_id","region_name","latitude","longitude","observation_date","acquisition_time_utc","LST_Celsius","valid_fraction","LST_uncertainty","cloud_distance_km","product_generated_ms","quality_pass","inside_fraction","satellite","source_image_ids"])
        d["grid_id"]=d.grid_id.astype(str);d["acquisition_time_utc"]=_safe_date(d.acquisition_time_utc)
        d=d.loc[d.acquisition_time_utc.lt(cutoff)&d.quality_pass.fillna(False)].copy()
        if not d.empty: chunks.append(d)
    allobs=pd.concat(chunks,ignore_index=True)
    _,acq=_aggregate_acquisition(allobs,["LST_Celsius"],"accepted Landsat 8/9 daytime LST observations",cutoff)
    _write_parquet(acq,HISTORICAL/"lst_acquisition_summary.parquet")
    monthly=_period_summary(acq,["LST_Celsius"],"monthly");yearly=_period_summary(acq,["LST_Celsius"],"yearly");seasonal=_period_summary(acq,["LST_Celsius"],"seasonal")
    monthly.to_csv(HISTORICAL/"lst_monthly_summary.csv",index=False);yearly.to_csv(HISTORICAL/"lst_yearly_summary.csv",index=False);seasonal.to_csv(HISTORICAL/"lst_seasonal_summary.csv",index=False)
    _write_parquet(monthly,HISTORICAL/"lst_monthly_summary.parquet");_write_parquet(yearly,HISTORICAL/"lst_yearly_summary.parquet");_write_parquet(seasonal,HISTORICAL/"lst_seasonal_summary.parquet")
    return {"source_rows_included":len(allobs),"acquisition_region_rows":len(acq),"first_acquisition_utc":str(acq.acquisition_time_utc.min()),"last_acquisition_utc":str(acq.acquisition_time_utc.max()),"unique_acquisitions":int(acq.acquisition_time_utc.nunique()),"cutoff_exclusive":cutoff.isoformat(),"months_with_observations":int(monthly.month.nunique()),"region_month_combinations":len(monthly),"years_with_observations":int(yearly.year.nunique()),"region_year_combinations":len(yearly),"seconds":time.perf_counter()-started}
