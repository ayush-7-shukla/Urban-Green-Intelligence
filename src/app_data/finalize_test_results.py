"""Run and record Application Phase 1A's requested full test suite."""
from __future__ import annotations
import json,re,subprocess,sys
from pathlib import Path
from src.app_data.common import APP,REPORTS,atomic_json
from src.app_data.manifest import build_manifest
from src.app_data.prepare_local import _cutoff

def main():
    cmd=[sys.executable,"-m","pytest","tests","-q"]
    p=subprocess.run(cmd,capture_output=True,text=True)
    output=(p.stdout or "")+(p.stderr or "")
    m=re.search(r"(?:(\d+) passed)?(?:,?\s*(\d+) failed)?(?:,?\s*(\d+) skipped)?\s+in\s+([\d.]+)s",output)
    if not m: raise RuntimeError("Could not parse pytest summary; inspect command output:\n"+output[-1000:])
    passed,failed,skipped=map(lambda x:int(x or 0),m.group(1,2,3));seconds=float(m.group(4))
    geometry_status="not_run"
    geometry_report=REPORTS/"local_geometry_acceptance.json"
    if geometry_report.exists():
        geometry_status=json.loads(geometry_report.read_text(encoding="utf-8")).get("status","unknown")
    result={"command":".venv/Scripts/python.exe -m pytest tests -q","passed":passed,"failed":failed,"skipped":skipped,"runtime_seconds":seconds,"exit_code":p.returncode,"earth_engine_accessed":False,"local_geometry_integration":geometry_status,"scope":"Full project suite; Phase 1A includes fixture regressions and a test against the existing authoritative GeoJSON files. No Earth Engine requests were made.","summary_line":m.group(0).strip()}
    atomic_json(REPORTS/"test_results.json",result)
    summary=json.loads((APP/"overview/dashboard_summary.json").read_text(encoding="utf-8"))
    summary["application_phase1a_test_suite"]={"status":"passed" if p.returncode==0 else "failed",**result}
    atomic_json(APP/"overview/dashboard_summary.json",summary)
    path=REPORTS/"app_phase1a_completion_report.md"
    t=path.read_text(encoding="utf-8")
    new=f"- Full project test suite: **{passed} passed, {failed} failed, {skipped} skipped** in {seconds:.2f} seconds. Geometry source-property mapping has fixture regression coverage; local authoritative GeoJSON integration status: **{geometry_status}**. No Earth Engine access was used. See `test_results.json`."
    # Replace this managed section on reruns rather than accumulating duplicate results.
    t=t.split("\n\n## Automated tests",1)[0]
    t += "\n\n## Automated tests\n\n"+new+"\n"
    path.write_text(t,encoding="utf-8")
    manifest=build_manifest(_cutoff())
    checks=[]
    from src.app_data.common import sha256_file
    for a in manifest["artifacts"]:
        q=APP/a["relative_path"]
        if not q.exists() or sha256_file(q)!=a["sha256"]:checks.append(a["relative_path"])
    if checks: raise RuntimeError("Manifest mismatch after test-status update: "+str(checks))
    print(json.dumps({"test_results":result,"app_manifest_artifact_count":manifest["artifact_count"],"manifest_checksums_valid":True},indent=2))
    return p.returncode
if __name__=="__main__":sys.exit(main())
