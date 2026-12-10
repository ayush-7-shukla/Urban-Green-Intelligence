from fastapi.testclient import TestClient
from backend.app.main import app

def test_live_and_ready():
    with TestClient(app) as c:
        assert c.get('/health').status_code==200
        assert c.get('/api/v1/health').status_code==200
        r=c.get('/api/v1/ready'); assert r.status_code==200 and r.json()['data']['status']=='ready'

def test_authoritative_geometry_counts():
    with TestClient(app) as c:
        assert len(c.get('/api/v1/geometry/regions').json()['features'])==6
        assert len(c.get('/api/v1/geometry/grids').json()['features'])==2400
        r=c.get('/api/v1/geometry/grids',params={'region':'clement_town'})
        assert len(r.json()['features'])==400

def test_forecast_demo_and_exact_timestamps():
    with TestClient(app) as c:
        av=c.get('/api/v1/forecasts/availability',params={'region':'clement_town','model':'ridge_regression','horizon_hours':24}).json()['data']
        row=next(x for x in av if x['target_acquisition_time_utc']=='2026-05-17T05:17:34.218000+00:00')
        params={k:row[k] for k in ['forecast_issue_time_utc','target_acquisition_time_utc']}
        params.update(region='clement_town',model='ridge_regression',horizon_hours=24)
        data=c.get('/api/v1/forecasts/map',params=params).json()['data']
        assert data['coverage']['available_grid_cells']==400 and data['coverage']['coverage_pct']==100.0
        assert len(data['cells'])==400
        assert c.get('/api/v1/forecasts/summary',params=params).json()['data']['metrics']['retrospective_evaluation']['paired_observation_count']==400

def test_real_observation_and_model_artifacts():
    with TestClient(app) as c:
        assert len(c.get('/api/v1/models').json()['data'])==6
        assert c.get('/api/v1/models/comparison').json()['cohort']['test_used'] is False
        dates=c.get('/api/v1/vegetation/availability',params={'region':'FRI'}).json()['data']
        assert dates
        d=dates[-1]['observation_date']
        r=c.get('/api/v1/vegetation/map',params={'region':'FRI','observation_date':d,'index':'NDVI'})
        assert r.status_code==200 and r.json()['data']['cells']
        assert c.get('/api/v1/historical/lst',params={'frequency':'yearly'}).json()['data']
        assert c.get('/api/v1/historical/vegetation',params={'frequency':'seasonal'}).json()['data']

def test_errors_and_inference_replay():
    with TestClient(app) as c:
        assert c.get('/api/v1/geometry/grids/../bad').status_code in (404,422)
        assert c.get('/api/v1/vegetation/map',params={'region':'FRI','observation_date':'2020-01-01','index':'BAD'}).status_code==400
        sample=c.get('/api/v1/models/predictions/sample',params={'limit':1,'model_id':'ridge_regression'}).json()['data'][0]
        out=c.post('/api/v1/inference/archived',json={'record_id':sample['record_id'],'model_id':'ridge_regression'})
        assert out.status_code==200 and out.json()['data']['agreement_within_1e-5_Celsius']

def test_all_trained_archived_models_replay():
    with TestClient(app) as c:
        for model in ['linear_regression','ridge_regression','random_forest','xgboost']:
            sample=c.get('/api/v1/models/predictions/sample',params={'limit':1,'model_id':model}).json()['data'][0]
            out=c.post('/api/v1/inference/archived',json={'record_id':sample['record_id'],'model_id':model})
            assert out.status_code==200, out.text
            assert out.json()['data']['agreement_within_1e-5_Celsius'] is True

def test_prediction_sample_exact_record_filter():
    with TestClient(app) as c:
        seed=c.get('/api/v1/models/predictions/sample',params={'limit':1,'model_id':'ridge_regression'}).json()['data'][0]
        r=c.get('/api/v1/models/predictions/sample',params={
            'limit':1,'region':seed['region_name'],'model_id':seed['model_name'],
            'horizon_hours':seed['forecast_horizon_hours'],
            'target_acquisition_time_utc':seed['target_acquisition_time'],
            'grid_id':seed['grid_id'],'record_id':seed['record_id']
        })
        assert r.status_code==200 and len(r.json()['data'])==1
        assert r.json()['data'][0]['record_id']==seed['record_id']
        assert r.json()['metadata']['partition']=='validation' and r.json()['metadata']['test_used'] is False

def test_openapi_present():
    with TestClient(app) as c:
        spec=c.get('/openapi.json').json()
        assert '/api/v1/forecasts/map' in spec['paths']
        assert '/api/v1/inference/archived' in spec['paths']
