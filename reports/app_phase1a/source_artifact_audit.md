# Source and environment audit

- Python: 3.12.5
- Disk free: 119.02 GB
- Memory: {'available': False}
- Project dependency check: passed before this phase; no packages installed.
- Spatial stack: Earth Engine API present; Shapely/PyProj/GeoPandas not installed, so local validation uses source-provided EPSG:32644 center/area fields and dependency-free GeoJSON checks.
- Test-safe cutoff derived only from date-level split manifest: exclusive from 2026-05-25 05:17:45.997+00:00.
- No test partition/target was opened.

## Audited inputs

| Path | Bytes | SHA-256 prefix | Rows |
|---|---:|---|---:|
| `DATA_DICTIONARY.md` | 25,453 | `2c79e9d803a32eb8` | — |
| `DECISIONS.md` | 12,919 | `6af79ad89695624a` | — |
| `METHODOLOGY.md` | 28,645 | `1c2fbe6f37d125cf` | — |
| `PROGRESS.md` | 8,664 | `a5f8d2c7910178e1` | — |
| `PROJECT_CONTEXT.md` | 6,190 | `1f50d65bfbfb605e` | — |
| `README.md` | 6,226 | `e91f018d0e94dd1c` | — |
| `config/config.yaml` | 2,222 | `8a91dbb9232f0922` | — |
| `data/final/DATASET_MANIFEST.json` | 27,526 | `59afb2b400ab8d9b` | — |
| `data/final/metadata/UGI_Validation_Metadata.parquet` | 1,563,345 | `fda562003d851eae` | 20078 |
| `data/final/splits/UGI_Split_Manifest.csv` | 706 | `259edf1386af99c6` | — |
| `data/final/splits/UGI_Validation.parquet` | 1,876,224 | `d68293f9e0585943` | 20078 |
| `data/predictions/ml_phase1/validation/UGI_All_Model_Validation_Predictions.csv` | 5,118,981 | `c4c15320b1738f90` | — |
| `data/predictions/ml_phase1/validation/UGI_All_Model_Validation_Predictions_Long.csv` | 33,648,527 | `0b4601555861810d` | — |
| `data/predictions/ml_phase1/validation/climatology_validation_predictions.csv` | 7,076,708 | `500933a6434ea0ef` | — |
| `data/predictions/ml_phase1/validation/linear_regression_validation_predictions.csv` | 6,704,639 | `4d89551392bb93b9` | — |
| `data/predictions/ml_phase1/validation/persistence_validation_predictions.csv` | 6,580,034 | `09718d110b6a0ca8` | — |
| `data/predictions/ml_phase1/validation/random_forest_validation_predictions.csv` | 6,619,016 | `2b6e5ba1bab035ff` | — |
| `data/predictions/ml_phase1/validation/xgboost_validation_predictions.csv` | 6,508,674 | `8fc45d1f4bd6ac31` | — |
| `data/predictions/ml_phase2/validation/UGI_All_Model_Validation_Predictions_Long.csv` | 42,451,398 | `97c022afa18d1ec8` | — |
| `data/processed/historical/by_year/year=2018/historical_monitoring_2018.parquet` | 746,971 | `976c1b52d139bba2` | 17491 |
| `data/processed/historical/by_year/year=2019/historical_monitoring_2019.parquet` | 925,841 | `cbe53f09fd9d9639` | 13857 |
| `data/processed/historical/by_year/year=2020/historical_monitoring_2020.parquet` | 783,736 | `35c07022144ad9c9` | 11971 |
| `data/processed/historical/by_year/year=2021/historical_monitoring_2021.parquet` | 1,014,227 | `a4eeaba56b2f145d` | 17482 |
| `data/processed/historical/by_year/year=2022/historical_monitoring_2022.parquet` | 2,041,946 | `9dfa0293da5ae167` | 29553 |
| `data/processed/historical/by_year/year=2023/historical_monitoring_2023.parquet` | 2,050,729 | `3474d395af461437` | 29781 |
| `data/processed/historical/by_year/year=2024/historical_monitoring_2024.parquet` | 1,966,671 | `d9061e91c3ee8fcd` | 28387 |
| `data/processed/historical/by_year/year=2025/historical_monitoring_2025.parquet` | 1,637,544 | `f88f44a9920d867d` | 23944 |
| `data/processed/historical/by_year/year=2026/historical_monitoring_2026.parquet` | 1,733,778 | `5c184eb0240387aa` | 24997 |
| `data/processed/landsat/historical_by_year/year=2018/landsat_2018_clean.parquet` | 647,819 | `fdf7b7a4323d17aa` | 17491 |
| `data/processed/landsat/historical_by_year/year=2019/landsat_2019_clean.parquet` | 530,890 | `8df3daddce795f26` | 13857 |
| `data/processed/landsat/historical_by_year/year=2020/landsat_2020_clean.parquet` | 484,467 | `3d5e085f46c57d49` | 11971 |
| `data/processed/landsat/historical_by_year/year=2021/landsat_2021_clean.parquet` | 652,432 | `61eacdf04e2efebc` | 17482 |
| `data/processed/landsat/historical_by_year/year=2022/landsat_2022_clean.parquet` | 1,077,967 | `810bf348897c041b` | 29553 |
| `data/processed/landsat/historical_by_year/year=2023/landsat_2023_clean.parquet` | 1,029,683 | `34400506900b89f9` | 29781 |
| `data/processed/landsat/historical_by_year/year=2024/landsat_2024_clean.parquet` | 1,055,213 | `1fd1931ee7c75299` | 28387 |
| `data/processed/landsat/historical_by_year/year=2025/landsat_2025_clean.parquet` | 842,248 | `648eaca1aa71fe27` | 23944 |
| `data/processed/landsat/historical_by_year/year=2026/landsat_2026_clean.parquet` | 903,150 | `f3cbb5aeaddba486` | 24997 |
| `data/processed/sentinel2/historical_by_year/year=2018/sentinel2_2018_clean.parquet` | 2,514,868 | `0dce87b172307b0b` | 76026 |
| `data/processed/sentinel2/historical_by_year/year=2019/sentinel2_2019_clean.parquet` | 3,475,476 | `86b6361f6afdcb22` | 99993 |
| `data/processed/sentinel2/historical_by_year/year=2020/sentinel2_2020_clean.parquet` | 3,562,417 | `648c9f4fa4bfe2d3` | 102952 |
| `data/processed/sentinel2/historical_by_year/year=2021/sentinel2_2021_clean.parquet` | 3,706,995 | `90594fb32ec5444f` | 108116 |
| `data/processed/sentinel2/historical_by_year/year=2022/sentinel2_2022_clean.parquet` | 3,661,791 | `b0b0beee36da245f` | 107849 |
| `data/processed/sentinel2/historical_by_year/year=2023/sentinel2_2023_clean.parquet` | 3,397,281 | `d0e14ca22aa44688` | 101710 |
| `data/processed/sentinel2/historical_by_year/year=2024/sentinel2_2024_clean.parquet` | 3,866,119 | `19344deaa55712e1` | 114923 |
| `data/processed/sentinel2/historical_by_year/year=2025/sentinel2_2025_clean.parquet` | 4,304,849 | `ecb3c556c3baea8f` | 128827 |
| `data/processed/sentinel2/historical_by_year/year=2026/sentinel2_2026_clean.parquet` | 3,870,763 | `29dc25babd476a10` | 114927 |
| `data/raw/grid/grid_metadata.parquet` | 74,505 | `722f8b8a286793cf` | 2400 |
| `models/ml_phase1_v1/climatology_reference.csv` | 4,411,754 | `8ed1fc89b09f5239` | — |
| `models/ml_phase1_v1/climatology_reference.parquet` | 331,339 | `6d3883c06c43b534` | 29324 |
| `models/ml_phase1_v1/climatology_validation_reference_choices.csv` | 1,966,463 | `e63c5215a91a3120` | — |
| `models/ml_phase1_v1/feature_allowlist.json` | 1,449 | `35037109dfb11f58` | — |
| `models/ml_phase1_v1/linear_regression.joblib` | 2,050 | `7a4f18eeda90750c` | — |
| `models/ml_phase1_v1/linear_regression_coefficients.csv` | 1,325 | `7d4fee5d68ae3aed` | — |
| `models/ml_phase1_v1/linear_regression_intercept.json` | 97 | `a8898427a7304a05` | — |
| `models/ml_phase1_v1/model_manifest.json` | 10,847 | `f99f4f79dd3ea1b0` | — |
| `models/ml_phase1_v1/random_forest.joblib` | 269,827,009 | `f1b4df22cf0147d2` | — |
| `models/ml_phase1_v1/random_forest_feature_importance.csv` | 516 | `34b02140489e131b` | — |
| `models/ml_phase1_v1/reload_verification.json` | 1,138 | `a6b8b4d07780c69b` | — |
| `models/ml_phase1_v1/training_configuration.yaml` | 2,715 | `a728b2b1d1660ebb` | — |
| `models/ml_phase1_v1/xgboost.joblib` | 835,930 | `533f3cf8a4ec3738` | — |
| `models/ml_phase1_v1/xgboost.json` | 1,121,160 | `c49a2f43e40c8a79` | — |
| `models/ml_phase1_v1/xgboost_feature_importance_gain.csv` | 295 | `f0072a16e3579f0c` | — |
| `models/ml_phase2_v1/model_manifest.json` | 14,302 | `008db867d31d3bd6` | — |
| `models/ml_phase2_v1/model_registry.json` | 6,469 | `fccdf91390f4fa61` | — |
| `reports/ml_phase2/cross_validation_summary.csv` | 19,377 | `d77b6175372c0c1c` | — |
| `reports/ml_phase2/feature_importance.csv` | 3,943 | `166f8ada66dc9561` | — |
| `reports/ml_phase2/frontend_model_recommendation.md` | 976 | `baf8b332f22080ae` | — |
| `reports/ml_phase2/ml_phase2_completion_report.md` | 84,771 | `fa468e4ab6c142b5` | — |
| `reports/ml_phase2/model_comparison.csv` | 2,431 | `6608d46f3dfaa351` | — |
| `reports/ml_phase2/monthly_evaluation_summary.md` | 8,271 | `49107ce984475b86` | — |
| `reports/ml_phase2/phase1_vs_phase2_comparison.csv` | 1,506 | `cbb6d521c165bd48` | — |
| `reports/spatial_asset_verification.json` | 2,024 | `0b4fed19fc9f1bb3` | — |
| `src/ml/inference.py` | 2,183 | `66907a836831072a` | — |
