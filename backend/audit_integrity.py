"""File-byte checksum audit only; this script never reads scientific rows."""
import hashlib,json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()
checks=[]
app=json.loads((ROOT/'data/app/v1/APP_DATA_MANIFEST.json').read_text(encoding='utf-8'))
for item in app['artifacts']:
    p=ROOT/'data/app/v1'/item['relative_path']; actual=sha(p) if p.is_file() else None
    checks.append({'path':p.relative_to(ROOT).as_posix(),'expected':item['sha256'],'actual':actual,'pass':actual==item['sha256']})
ds=json.loads((ROOT/'data/final/DATASET_MANIFEST.json').read_text(encoding='utf-8'))
for item in ds['files']:
    p=ROOT/item['file_path']; actual=sha(p) if p.is_file() else None
    checks.append({'path':item['file_path'],'expected':item['sha256'],'actual':actual,'pass':actual==item['sha256'],'locked_test_file_bytes_only':('UGI_Test' in p.name or 'UGI_Test' in p.as_posix())})
models=json.loads((ROOT/'models/ml_phase2_v1/model_manifest.json').read_text(encoding='utf-8'))
for item in models.get('models',{}).values():
    for key,hashkey in [('artifact_path','artifact_sha256'),('joblib_artifact_path','joblib_sha256')]:
        if item.get(key):
            p=ROOT/item[key]; actual=sha(p) if p.is_file() else None
            checks.append({'path':item[key],'expected':item.get(hashkey),'actual':actual,'pass':actual==item.get(hashkey)})
out={'checks':len(checks),'passed':sum(bool(x['pass']) for x in checks),'failed':[x for x in checks if not x['pass']],'test_rows_or_targets_parsed':False,'locked_test_verification':'byte-level SHA-256 only'}
(ROOT/'reports/app_phase1b/source_integrity_audit.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in out.items() if k!='failed'},indent=2))
if out['failed']: raise SystemExit(1)
