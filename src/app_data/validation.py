"""Dependency-free GeoJSON and application dataset integrity checks."""
from __future__ import annotations
import json, math
from pathlib import Path
import numpy as np
import pandas as pd
from src.app_data.common import *


def _geometry_coords(g):
    typ=g.get("type");c=g.get("coordinates")
    if typ=="Polygon": return [c]
    if typ=="MultiPolygon": return c
    return []

def _segments_intersect(a,b,c,d):
    def orient(p,q,r): return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    o1,o2,o3,o4=orient(a,b,c),orient(a,b,d),orient(c,d,a),orient(c,d,b)
    eps=1e-12
    return o1*o2 < -eps and o3*o4 < -eps

def _ring_self_intersects(ring):
    pts=[tuple(p[:2]) for p in ring]
    if len(pts)<4 or pts[0]!=pts[-1]: return True
    n=len(pts)-1
    for i in range(n):
        for j in range(i+1,n):
            if j in (i,i+1) or (i==0 and j==n-1): continue
            if _segments_intersect(pts[i],pts[i+1],pts[j],pts[j+1]): return True
    return False

def _bbox_geometry(g):
    pts=[]
    def walk(x):
        if isinstance(x,(int,float)) and len(pts)>=0: return
        if isinstance(x,list) and x and isinstance(x[0],(int,float)): pts.append((float(x[0]),float(x[1])))
        elif isinstance(x,list):
            for y in x: walk(y)
    walk(g.get("coordinates",[]))
    if not pts:return None
    return [min(x for x,y in pts),min(y for x,y in pts),max(x for x,y in pts),max(y for x,y in pts)]


def _utm44n(lon: float, lat: float) -> tuple[float, float]:
    """Project WGS84 lon/lat to UTM 44N (EPSG:32644), using standard Snyder series."""
    a=6378137.0; f=1/298.257223563; e2=f*(2-f); ep2=e2/(1-e2); k0=0.9996
    phi=math.radians(lat); lam=math.radians(lon); lam0=math.radians(81.0)
    n=a/math.sqrt(1-e2*math.sin(phi)**2); t=math.tan(phi)**2; c=ep2*math.cos(phi)**2
    aa=math.cos(phi)*(lam-lam0)
    m=a*((1-e2/4-3*e2**2/64-5*e2**3/256)*phi
      -(3*e2/8+3*e2**2/32+45*e2**3/1024)*math.sin(2*phi)
      +(15*e2**2/256+45*e2**3/1024)*math.sin(4*phi)
      -(35*e2**3/3072)*math.sin(6*phi))
    x=500000+k0*n*(aa+(1-t+c)*aa**3/6+(5-18*t+t*t+72*c-58*ep2)*aa**5/120)
    y=k0*(m+n*math.tan(phi)*(aa**2/2+(5-t+9*c+4*c*c)*aa**4/24+(61-58*t+t*t+600*c-330*ep2)*aa**6/720))
    return x,y


def _project_ring(ring):
    return [_utm44n(float(p[0]),float(p[1])) for p in ring[:-1]]


def _signed_area(poly):
    return sum(poly[i][0]*poly[(i+1)%len(poly)][1]-poly[(i+1)%len(poly)][0]*poly[i][1] for i in range(len(poly)))/2


def _polygon_centroid(poly):
    cross=[poly[i][0]*poly[(i+1)%len(poly)][1]-poly[(i+1)%len(poly)][0]*poly[i][1] for i in range(len(poly))]
    twice=sum(cross)
    if abs(twice)<1e-12: return (sum(x for x,y in poly)/len(poly),sum(y for x,y in poly)/len(poly))
    return (sum((poly[i][0]+poly[(i+1)%len(poly)][0])*cross[i] for i in range(len(poly)))/(3*twice),
            sum((poly[i][1]+poly[(i+1)%len(poly)][1])*cross[i] for i in range(len(poly)))/(3*twice))


def _convex_clip(subject, clip):
    """Clip a convex polygon by another convex polygon; returns projected vertices."""
    output=list(subject); orient=1 if _signed_area(clip)>=0 else -1
    for i,a in enumerate(clip):
        b=clip[(i+1)%len(clip)]; inp=output; output=[]
        if not inp: break
        def inside(p): return orient*((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])) >= -1e-7
        def intersect(p,q):
            rx=q[0]-p[0]; ry=q[1]-p[1]; sx=b[0]-a[0]; sy=b[1]-a[1]
            den=rx*sy-ry*sx
            if abs(den)<1e-15: return q
            t=((a[0]-p[0])*sy-(a[1]-p[1])*sx)/den
            return (p[0]+t*rx,p[1]+t*ry)
        prev=inp[-1]
        for cur in inp:
            if inside(cur):
                if not inside(prev): output.append(intersect(prev,cur))
                output.append(cur)
            elif inside(prev): output.append(intersect(prev,cur))
            prev=cur
    return output


def _convex(poly, eps=1e-8):
    signs=[]
    for i in range(len(poly)):
        a=poly[i]; b=poly[(i+1)%len(poly)]; c=poly[(i+2)%len(poly)]
        cross=(b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])
        if abs(cross)>eps: signs.append(cross>0)
    return not signs or all(x==signs[0] for x in signs)


def _overlap_audit(items, area_tolerance_m2=1e-3):
    """Sweep projected polygon bounds, then calculate convex intersection area."""
    prepared=[]
    for key,poly in items:
        if not _convex(poly): raise AssertionError(f"Non-convex polygon not supported by overlap audit: {key}")
        prepared.append((min(x for x,y in poly),max(x for x,y in poly),min(y for x,y in poly),max(y for x,y in poly),key,poly))
    prepared.sort(key=lambda z:z[0]); active=[]; positive=[]; pairs=0
    for item in prepared:
        minx,maxx,miny,maxy,key,poly=item
        active=[x for x in active if x[1]>=minx-1e-6]
        for other in active:
            if min(maxy,other[3])-max(miny,other[2])<=1e-6: continue
            pairs+=1
            inter=_convex_clip(poly,other[5])
            area=abs(_signed_area(inter)) if len(inter)>=3 else 0.0
            if area>area_tolerance_m2: positive.append({"feature_a":str(key),"feature_b":str(other[4]),"overlap_area_m2":area})
        active.append(item)
    return {"candidate_pairs_checked":pairs,"positive_area_overlap_count":len(positive),"positive_area_overlaps":positive[:20],"area_tolerance_m2":area_tolerance_m2}


def validate_local_geometry_and_joins(catalog:pd.DataFrame, forecasts:pd.DataFrame, demo_time:str|None=None, preview:bool=True):
    """Validate exported GeoJSON against catalog and archived forecasts; uses local files only."""
    regions=json.loads((GEOMETRY/"study_regions.geojson").read_text(encoding="utf-8"))["features"]
    grid=json.loads((GEOMETRY/"grid_100m.geojson").read_text(encoding="utf-8"))["features"]
    region_check=validate_feature_collection(GEOMETRY/"study_regions.geojson","regions",6,REGIONS)
    grid_check=validate_feature_collection(GEOMETRY/"grid_100m.geojson","grid",2400,REGIONS)
    reg_by_id={str(f["properties"]["region_id"]):f for f in regions}
    assert len(reg_by_id)==6,"duplicate or missing region IDs"
    reg_by_name={f["properties"]["region_name"]:f for f in regions}
    assert set(reg_by_name)==set(REGIONS)
    c=catalog.copy(); c["grid_id"]=c.grid_id.astype(str)
    grid_by_id={str(f["properties"]["grid_id"]):f for f in grid}
    assert len(grid_by_id)==2400 and set(grid_by_id)==set(c.grid_id),"grid IDs do not exactly match catalog"
    counts={}; id_region={}; projected=[]; area_values=[]; center_errors=[]; inside_ratios=[]; clipped_areas=[]; bounds=[]
    byrid={}
    for f in grid:
        p=f["properties"]; gid=str(p["grid_id"]); rid=str(p["region_id"]); name=p["region_name"]
        assert rid in reg_by_id and reg_by_id[rid]["properties"]["region_name"]==name, f"region asset mismatch: {gid}"
        assert id_region.get(gid) is None
        id_region[gid]=(rid,name); counts[name]=counts.get(name,0)+1; byrid.setdefault(rid,[]).append(f)
        row=c.loc[c.grid_id.eq(gid)].iloc[0]
        assert str(row.region_id)==rid and row.region_name==name, f"catalog assignment mismatch: {gid}"
        poly=_project_ring(f["geometry"]["coordinates"][0]); assert _convex(poly),f"non-convex grid polygon {gid}"
        projected.append((gid,poly)); area=abs(_signed_area(poly)); area_values.append(area)
        cx,cy=_polygon_centroid(poly); center_errors.append(math.hypot(cx-float(p["easting"]),cy-float(p["northing"])))
        inside=reg_by_id[rid]["geometry"]["coordinates"][0]; ipoly=_project_ring(inside)
        clipped=_convex_clip(poly,ipoly); intersect_area=abs(_signed_area(clipped)) if len(clipped)>=3 else 0
        inside_ratios.append(intersect_area/area if area else 0); clipped_areas.append(intersect_area)
        bounds.append(_bbox_geometry(f["geometry"]))
    assert counts=={name:400 for name in REGIONS},counts
    region_specific={}
    for name in REGIONS:
        slug=slugify(name); path=GEOMETRY/"regions"/f"{slug}.geojson"
        fc=json.loads(path.read_text(encoding="utf-8")); feats=fc["features"]
        expected={gid:f for gid,f in grid_by_id.items() if f["properties"]["region_name"]==name}
        actual={str(f["properties"]["grid_id"]):f for f in feats}
        assert len(feats)==400 and set(actual)==set(expected),f"regional subset mismatch: {name}"
        assert all(actual[k]["geometry"]==expected[k]["geometry"] and actual[k]["properties"]==expected[k]["properties"] for k in expected),f"regional file content differs: {name}"
        region_specific[name]={"features":len(feats),"grid_ids_match":True,"geometry_and_properties_match":True}
    # Geometry join is a validated many-to-one join: each prediction maps to exactly one static polygon.
    gdf=pd.DataFrame([{"grid_id":k,"geometry_region":v[1],"region_id":v[0]} for k,v in id_region.items()])
    joined=forecasts.copy(); joined["grid_id"]=joined.grid_id.astype(str)
    merged=joined.merge(gdf,on="grid_id",how="left",validate="many_to_one",indicator=True)
    unmatched=int(merged._merge.ne("both").sum()); mismatches=int(merged.region_name.ne(merged.geometry_region).sum())
    assert unmatched==0 and mismatches==0 and len(merged)==len(joined)
    assert not joined.duplicated(["model_name","record_id"]).any()
    inside_fraction_diff=max(abs(float(f["properties"]["inside_fraction"])-r) for f,r in zip(grid,inside_ratios))
    assert inside_fraction_diff<=0.005, f"source inside_fraction differs from projected local intersections by {inside_fraction_diff:.6f}"
    geom_overlap=_overlap_audit(projected)
    region_projected=[(name,_project_ring(f["geometry"]["coordinates"][0])) for name,f in reg_by_name.items()]
    region_areas={name:abs(_signed_area(poly)) for name,poly in region_projected}
    source_region_areas={name:float(feature["properties"]["area_km2"]) for name,feature in reg_by_name.items() if "area_km2" in feature["properties"]}
    region_area_property_delta={name:region_areas[name]-source_region_areas[name]*1e6 for name in region_areas if name in source_region_areas}
    if source_region_areas:
        assert max(abs(region_area_property_delta[name])/(source_region_areas[name]*1e6) for name in region_area_property_delta)<0.001, "projected area differs from source area_km2 property by over 0.1%"
    region_overlap=_overlap_audit(region_projected)
    assert geom_overlap["positive_area_overlap_count"]==0,geom_overlap
    assert region_overlap["positive_area_overlap_count"]==0,region_overlap
    all_forecasts=merged
    if demo_time is None: demo_time="2026-05-17T05:17:34.218000+00:00"
    demo=all_forecasts.loc[all_forecasts.region_name.eq("Clement Town")&all_forecasts.model_name.eq("ridge_regression")&all_forecasts.forecast_horizon_hours.eq(24)&(pd.to_datetime(all_forecasts.target_acquisition_time,utc=True)==pd.Timestamp(demo_time))].copy()
    demo=demo.sort_values("grid_id"); demo_ids=set(demo.grid_id)
    assert len(demo)==400 and demo.grid_id.nunique()==400 and demo_ids=={gid for gid,f in grid_by_id.items() if f["properties"]["region_name"]=="Clement Town"}
    assert demo.predicted_LST_Celsius.notna().all() and demo.actual_LST_Celsius.notna().all()
    demo_issue=pd.to_datetime(demo.forecast_issue_time,utc=True); demo_target=pd.to_datetime(demo.target_time,utc=True)
    demo_acquisition=pd.to_datetime(demo.target_acquisition_time,utc=True)
    assert np.allclose((demo_target-demo_issue).dt.total_seconds()/3600,24,rtol=0,atol=1e-8)
    assert (demo_target==demo_acquisition).all(),"demo target and acquisition timestamps differ"
    preview_path=None
    if preview:
        import os, tempfile
        os.environ.setdefault("MPLCONFIGDIR",str(Path(tempfile.gettempdir())/"ugi-matplotlib-cache"))
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.collections import PolyCollection
        polys=[]; values=[]
        for row in demo.itertuples(index=False):
            geom=grid_by_id[str(row.grid_id)]["geometry"]["coordinates"][0]
            polys.append([_utm44n(x,y) for x,y,*_ in geom[:-1]])
            values.append(float(row.predicted_LST_Celsius))
        fig,ax=plt.subplots(figsize=(9,8),layout="constrained")
        coll=PolyCollection(polys,array=np.asarray(values),cmap="RdYlBu_r",edgecolors="#374151",linewidths=.12)
        ax.add_collection(coll); ax.autoscale(); ax.set_aspect("equal")
        cb=fig.colorbar(coll,ax=ax,shrink=.78); cb.set_label("Predicted daytime Landsat LST (°C)")
        region=reg_by_name["Clement Town"]["geometry"]["coordinates"][0]; outline=[_utm44n(x,y) for x,y,*_ in region]
        ax.plot([p[0] for p in outline],[p[1] for p in outline],color="black",linewidth=1.1,label="Clement Town study boundary")
        ax.set_xlabel("UTM easting (m), EPSG:32644"); ax.set_ylabel("UTM northing (m), EPSG:32644")
        ax.set_title("Clement Town | Ridge Regression | 24-hour horizon\nTarget acquisition 2026-05-17 05:17 UTC — Archived validation forecast")
        ax.legend(loc="upper right",fontsize=8); ax.grid(alpha=.2)
        out=REPORTS.parent/"figures"/"app_phase1a"/"clement_town_ridge_24h_archived_validation.png"; out.parent.mkdir(parents=True,exist_ok=True)
        fig.savefig(out,dpi=180); plt.close(fig); preview_path=out
    return {"status":"PASS","study_regions":region_check,"grid":grid_check,"region_grid_counts":counts,
      "region_specific_files":region_specific,"catalog_grid_ids_match":True,"grid_region_assignments_match":True,
      "projected_crs":"EPSG:32644 (WGS84 to UTM zone 44N, WGS84 ellipsoid)",
      "projected_grid_area_m2":{"min":min(area_values),"mean":sum(area_values)/len(area_values),"max":max(area_values),"total_full_cell_area":sum(area_values)},
      "projected_region_area_m2_by_name":region_areas,
      "projected_region_area_total_m2":sum(region_areas.values()),
      "source_region_area_properties_km2":source_region_areas,
      "projected_minus_source_area_property_m2_by_region":region_area_property_delta,
      "max_abs_projected_minus_source_area_property_m2":max(map(abs,region_area_property_delta.values())) if region_area_property_delta else None,
      "nominal_study_area_m2":2400*10000,
      "grid_area_intersecting_assigned_regions_m2":sum(clipped_areas),
      "max_centroid_to_source_easting_northing_error_m":max(center_errors),
      "grid_inside_fraction_from_polygon_intersection":{"min":min(inside_ratios),"mean":sum(inside_ratios)/len(inside_ratios),"max":max(inside_ratios),"source_property_max_abs_difference":inside_fraction_diff,"comparison_tolerance_fraction":0.005},
      "grid_overlap_audit":geom_overlap,"study_region_overlap_audit":region_overlap,
      "prediction_polygon_join":{"prediction_rows":len(joined),"unmatched_polygon_grid_ids":unmatched,"region_mismatches":mismatches,"row_multiplication":len(merged)-len(joined),"duplicate_model_record_keys":int(joined.duplicated(["model_name","record_id"]).sum()),"every_grid_matches_one_polygon":True},
      "demo":{"region":"Clement Town","model":"ridge_regression","horizon_hours":24,"target_acquisition_time_utc":pd.Timestamp(demo_time).isoformat(),"forecast_issue_time_utc":sorted(demo_issue.unique().astype(str).tolist()),"target_time_utc":sorted(demo_target.unique().astype(str).tolist()),"rows":len(demo),"unique_grid_ids":demo.grid_id.nunique(),"coverage_cells":400,"actual_values_present":True,"predicted_values_present":True,"issue_target_interval_hours":sorted(((demo_target-demo_issue).dt.total_seconds()/3600).unique().tolist()),"preview_path":str(preview_path) if preview_path else None},
      "preview_path":str(preview_path) if preview_path else None}

def validate_feature_collection(path:Path,kind:str,expected_count:int,expected_regions=None):
    fc=json.loads(path.read_text(encoding="utf-8"));assert fc.get("type")=="FeatureCollection",f"{path}: not FeatureCollection"
    features=fc.get("features",[]);assert len(features)==expected_count,f"{kind} count {len(features)} != {expected_count}"
    ids=[];names=set();types={};bounds=[];invalid=[];nulls=0;empty=0;selfcross=0
    for i,f in enumerate(features):
        assert f.get("type")=="Feature",f"feature {i} invalid"
        g=f.get("geometry");p=f.get("properties") or {}
        if not g: nulls+=1;continue
        typ=g.get("type");types[typ]=types.get(typ,0)+1
        if not g.get("coordinates"):empty+=1;continue
        if kind=="grid":
            gid=p.get("grid_id");ids.append(str(gid) if gid is not None else None)
            names.add(str(p.get("region_name","")).replace("_"," "))
            assert typ=="Polygon",f"grid feature {gid} has geometry {typ}"
        else:
            names.add(str(p.get("name",p.get("region_name",""))).replace("_"," "))
            assert typ in {"Polygon","MultiPolygon"},f"region feature has geometry {typ}"
        b=_bbox_geometry(g)
        if b:
            bounds.append(b)
            assert -180<=b[0]<=180 and -180<=b[2]<=180 and -90<=b[1]<=90 and -90<=b[3]<=90,"coordinates not WGS84 lon/lat order"
            # All study geometries must fall around Dehradun, India.
            assert 76<=b[0]<=80 and 76<=b[2]<=80 and 28<=b[1]<=33 and 28<=b[3]<=33,"unexpected geography / possible coordinate swap"
        for poly in _geometry_coords(g):
            for ring in poly:
                if len(ring)<4 or ring[0][:2]!=ring[-1][:2]: invalid.append(i)
                if _ring_self_intersects(ring): selfcross+=1
    assert nulls==0 and empty==0,f"null/empty geometry count {nulls}/{empty}"
    assert not invalid,f"open/short rings: {len(invalid)}"
    assert selfcross==0,f"self-intersecting rings: {selfcross}"
    if kind=="grid":
        assert None not in ids and len(set(ids))==expected_count,"missing/duplicate grid IDs"
        assert set(names)==set(expected_regions),"grid features have unexpected region names"
    else: assert len(names)==expected_count and (expected_regions is None or names==set(expected_regions)),"region names mismatch"
    overall=[min(b[0] for b in bounds),min(b[1] for b in bounds),max(b[2] for b in bounds),max(b[3] for b in bounds)]
    return {"features":len(features),"geometry_types":types,"null_geometry_count":nulls,"empty_geometry_count":empty,"invalid_ring_count":len(invalid),"self_intersecting_ring_count":selfcross,
      "unique_grid_ids":len(set(ids)) if kind=="grid" else None,"region_names":sorted(names),"bbox_wgs84_lonlat":overall}


def validate_grid_catalog(catalog:pd.DataFrame):
    assert len(catalog)==2400 and catalog.grid_id.nunique()==2400
    counts=catalog.groupby("region_name").grid_id.nunique().to_dict()
    assert set(counts)==set(REGIONS) and set(counts.values())=={400},counts
    assert catalog.latitude.between(28,33).all() and catalog.longitude.between(76,80).all()
    assert np.isfinite(catalog[["easting","northing","cell_size_m","grid_area_m2","inside_fraction"]]).all().all()
    assert catalog.cell_size_m.eq(100).all() and catalog.grid_area_m2.eq(10000).all()
    assert catalog.inside_fraction.between(0,1).all()
    return {"rows":len(catalog),"region_counts":counts,"unique_ids":int(catalog.grid_id.nunique()),"elevation_missing":int(catalog.elevation_m.isna().sum()),
      "center_bounds_wgs84":[float(catalog.longitude.min()),float(catalog.latitude.min()),float(catalog.longitude.max()),float(catalog.latitude.max())],"nominal_cell_area_m2":10000}


def validate_app_data(catalog:pd.DataFrame,forecast:pd.DataFrame,coverage:pd.DataFrame,cutoff:pd.Timestamp,geometry_status:dict,source_hashes_before:dict):
    assert len(forecast)==120468 and forecast.groupby("model_name").record_id.nunique().eq(20078).all()
    assert forecast.duplicated(["model_name","record_id"]).sum()==0
    assert forecast.grid_id.isin(catalog.grid_id).all()
    assert forecast.groupby("record_id").actual_LST_Celsius.nunique().max()==1
    assert np.allclose(forecast.signed_error_Celsius,forecast.predicted_LST_Celsius-forecast.actual_LST_Celsius,atol=1e-9)
    assert np.allclose(forecast.absolute_error_Celsius,np.abs(forecast.signed_error_Celsius),atol=1e-9)
    assert set(forecast.forecast_horizon_hours)==set(HORIZONS)
    times=pd.to_datetime(forecast.target_acquisition_time,utc=True)
    assert times.max()<cutoff,"application forecasts extend to/on locked test cutoff"
    assert len(coverage)>0 and coverage.available_grid_cells.between(1,400).all()
    assert coverage.missing_grid_cells.eq(400-coverage.available_grid_cells).all()
    assert not (ROOT/"data/app/v1/test").exists()
    # Input SHA-256s are recalculated after the run; no original source is rewritten.
    changed=[]
    for rel,h in source_hashes_before.items():
        p=ROOT/rel
        if not p.exists() or sha256_file(p)!=h: changed.append(rel)
    assert not changed,f"source artifacts unexpectedly changed: {changed}"
    return {"prediction_rows":len(forecast),"models":int(forecast.model_name.nunique()),"records_per_model":20078,"duplicate_model_record_keys":0,"unmatched_grid_ids":0,
      "horizons_hours":sorted(map(int,forecast.forecast_horizon_hours.unique())),"available_combinations":len(coverage),"cutoff_exclusive_utc":cutoff.isoformat(),
      "test_rows_opened":False,"test_values_parsed":False,"source_files_changed":changed,"geometry_status":geometry_status.get("status")}
