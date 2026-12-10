"""Generate the five read-only, artifact-backed ML Phase 1 notebooks."""
from __future__ import annotations
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
NOTEBOOKS=ROOT/"notebooks"

PAGES=[
 ("05_ML_Prefit_Audit.ipynb","ML Phase 1 pre-fit audit","Review the pre-fit feature, archive, split-boundary and availability audits. This notebook does not read the held-out test feature or target values.",[
  "import json, pandas as pd\nfrom pathlib import Path\nroot=Path.cwd(); root=root.parent if not (root/'reports').exists() else root\nreport = (root / 'reports/ml_phase1/prefit_audit_report.md').read_text(encoding='utf-8')\nprint(report)",
  "variance=pd.read_csv(root/'reports/ml_phase1/prefit_feature_variance.csv')\ncorrelations=pd.read_csv(root/'reports/ml_phase1/development_feature_correlations.csv')\nvariance.head(), correlations.head()"]),
 ("06_ML_Baselines.ipynb","ML Phase 1 baselines","Inspect persistence and fixed-cutoff historical climatology predictions and validation metrics. This notebook loads saved outputs and does not fit models.",[
  "import pandas as pd\nfrom pathlib import Path\nroot=Path.cwd(); root=root.parent if not (root/'reports').exists() else root\nmetrics=pd.read_csv(root/'reports/ml_phase1/validation_metrics.csv')\nmetrics[metrics.model_name.isin(['persistence','historical_climatology'])]",
  "pred=pd.read_csv(root/'data/predictions/ml_phase1/validation/UGI_All_Model_Validation_Predictions_Long.csv')\npred[pred.model_name.isin(['persistence','historical_climatology'])].head()"]),
 ("07_ML_Linear_Regression_Random_Forest.ipynb","Linear Regression and Random Forest","Inspect the fitted Phase 1 artifacts, validation metrics and descriptive coefficient/importance outputs. No fitting or test evaluation occurs here.",[
  "import json, pandas as pd\nfrom pathlib import Path\nroot=Path.cwd(); root=root.parent if not (root/'reports').exists() else root\nmetrics=pd.read_csv(root/'reports/ml_phase1/validation_metrics.csv')\nmetrics[metrics.model_name.isin(['linear_regression','random_forest'])]",
  "coef=pd.read_csv(root/'models/ml_phase1_v1/linear_regression_coefficients.csv')\nimportance=pd.read_csv(root/'models/ml_phase1_v1/random_forest_feature_importance.csv')\ncoef, importance",
  "manifest=json.loads((root/'models/ml_phase1_v1/reload_verification.json').read_text())\nmanifest"]),
 ("08_ML_XGBoost.ipynb","XGBoost Phase 1","Inspect XGBoost validation results and saved model verification. No fitting or test evaluation occurs here.",[
  "import json, pandas as pd\nfrom pathlib import Path\nroot=Path.cwd(); root=root.parent if not (root/'reports').exists() else root\nmetrics=pd.read_csv(root/'reports/ml_phase1/validation_metrics.csv')\nmetrics[metrics.model_name.eq('xgboost')]",
  "importance=pd.read_csv(root/'models/ml_phase1_v1/xgboost_feature_importance_gain.csv')\nimportance",
  "manifest=json.loads((root/'models/ml_phase1_v1/reload_verification.json').read_text())\nmanifest['xgboost']"]),
 ("09_ML_Model_Comparison.ipynb","ML Phase 1 model comparison","Review the common-cohort validation comparison, subgroup diagnostics and figures. The test partition remains unevaluated.",[
  "import pandas as pd\nfrom pathlib import Path\nroot=Path.cwd(); root=root.parent if not (root/'reports').exists() else root\ncomparison=pd.read_csv(root/'reports/ml_phase1/model_comparison.csv')\ncomparison",
  "skill=pd.read_csv(root/'reports/ml_phase1/baseline_skill_metrics.csv')\nerrors=pd.read_csv(root/'reports/ml_phase1/horizon_metrics.csv')\nskill, errors.head()",
  "from IPython.display import Image, display\ndisplay(Image(filename=str(root/'reports/figures/ml_phase1/validation_mae_comparison.png')))" ]),
]

def markdown_cell(text): return {"cell_type":"markdown","metadata":{},"source":text.splitlines(True)}
def code_cell(text): return {"cell_type":"code","execution_count":None,"metadata":{},"outputs":[],"source":text.splitlines(True)}
for filename,title,description,codes in PAGES:
    cells=[markdown_cell(f"# {title}\n\n{description}\n\n**Scope guard:** validation-only reporting; do not load or score the test split."),*map(code_cell,codes)]
    doc={"cells":cells,"metadata":{"kernelspec":{"display_name":"Python 3","language":"python","name":"python3"},"language_info":{"name":"python","version":"3.12"}},"nbformat":4,"nbformat_minor":5}
    (NOTEBOOKS/filename).write_text(json.dumps(doc,indent=1,ensure_ascii=False)+"\n",encoding="utf-8")
print(f"Wrote {len(PAGES)} notebooks")
