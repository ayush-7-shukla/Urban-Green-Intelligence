"""Measure representative local endpoint latency against packaged app artifacts."""
import json,time,statistics
from pathlib import Path
from fastapi.testclient import TestClient
from backend.app.main import app

out_path=Path(__file__).resolve().parents[1]/'reports/app_phase1b/backend_performance_metrics.json'
t0=time.perf_counter(); client=TestClient(app); client.__enter__(); startup=(time.perf_counter()-t0)*1000
checks={}
def measure(name,path,params=None,method='GET',body=None):
    vals=[];sizes=[]
    for i in range(6):
        t=time.perf_counter()
        r=client.post(path,json=body) if method=='POST' else client.get(path,params=params)
        ms=(time.perf_counter()-t)*1000
        if r.status_code>=400: raise RuntimeError(f'{path}: {r.status_code} {r.text[:200]}')
        vals.append(ms);sizes.append(len(r.content))
    checks[name]={'cold_ms':round(vals[0],3),'warm_median_ms':round(statistics.median(vals[1:]),3),'warm_max_ms':round(max(vals[1:]),3),'response_bytes':sizes[0]}

av=client.get('/api/v1/forecasts/availability',params={'region':'clement_town','model':'ridge_regression','horizon_hours':24}).json()['data']
c=next(x for x in av if x['target_acquisition_time_utc']=='2026-05-17T05:17:34.218000+00:00')
sel={'region':'clement_town','model':'ridge_regression','horizon_hours':24,'target_acquisition_time_utc':c['target_acquisition_time_utc'],'forecast_issue_time_utc':c['forecast_issue_time_utc']}
v=client.get('/api/v1/vegetation/availability',params={'region':'FRI'}).json()['data'][-1]
sample=client.get('/api/v1/models/predictions/sample',params={'limit':1,'model_id':'ridge_regression'}).json()['data'][0]
measure('health','/api/v1/health')
measure('project_summary','/api/v1/project/summary')
measure('geometry_400_cells','/api/v1/geometry/grids',{'region':'clement_town'})
measure('forecast_availability','/api/v1/forecasts/availability',{'region':'clement_town','model':'ridge_regression','horizon_hours':24})
measure('forecast_map_400','/api/v1/forecasts/map',sel)
measure('forecast_summary_400','/api/v1/forecasts/summary',sel)
measure('vegetation_map','/api/v1/vegetation/map',{'region':'FRI','observation_date':v['observation_date'],'index':'NDVI'})
measure('historical_yearly','/api/v1/historical/lst',{'frequency':'yearly','region':'FRI'})
measure('model_comparison','/api/v1/models/comparison')
measure('inference_ridge','/api/v1/inference/archived',method='POST',body={'record_id':sample['record_id'],'model_id':'ridge_regression'})
client.__exit__(None,None,None)
obj={'startup_ms':round(startup,3),'runtime':'Windows Python 3.12 CPU local TestClient; six calls per endpoint, first cold and median of remaining five warm','memory':'not measured; no memory profiling dependency installed','measurements':checks}
out_path.write_text(json.dumps(obj,indent=2),encoding='utf-8');print(json.dumps(obj,indent=2))
