# Heat Risk v1 methodology

## Scope and terminology

Heat Risk Forecast classifies forecast land-surface temperature relative to the historical Landsat surface-temperature distribution. These categories are relative surface heat hazard indicators. They are not air temperature, validated human heat-health outcomes, a measure of individual exposure or vulnerability, or a confirmed emergency. “Low” does not mean medically safe.

The system is two-stage: an existing frozen regression method or baseline produces predicted LST, then the backend compares that value with fixed seasonal P50/P90 thresholds. It does not train a classifier on labels created from these thresholds.

## Reference cutoff and eligibility

The reference cutoff is **2026-01-22T05:18:33.033Z**, read from `validation.earliest_issue` in the frozen `data/final/splits/UGI_Split_Manifest.csv`. This is the earliest archived validation forecast issue. The calibration implementation did not read archived validation prediction rows or calculate validation classifications before freezing these thresholds.

The reference source is the existing quality-passed annual Landsat LST collection. A row is eligible only if `quality_pass` is true, LST is finite, acquisition time is strictly before the cutoff, and estimated availability is strictly before the cutoff. Availability uses product generation timestamp plus the project’s conservative 24-hour ingestion allowance. This is an estimate, not a measured per-asset publication timestamp. Duplicate records for a grid, region and exact acquisition timestamp are collapsed to the median LST before weighting.

Seasons use the acquisition month converted to Asia/Kolkata: DJF = December–February, MAM = March–May, JJA = June–August, and SON = September–November. A single study-area-wide set of thresholds is shared across all six regions and all forecast methods so region comparisons use the same reference.

## Acquisition-balanced thresholds

Within a season, each distinct Landsat acquisition receives total weight 1. Each retained grid observation in that acquisition receives weight `1 / number of eligible grid observations for that acquisition`. P50 and P90 use the weighted inverse empirical CDF: the threshold is the smallest observed temperature whose cumulative weight is at least `q × total weight`. This convention returns an observed temperature and avoids giving higher-coverage acquisitions more total influence. Ordinary unweighted linear-interpolation percentiles are included only as diagnostics.

The engineering support gate requires at least five distinct acquisitions, 100 distinct grid cells, and 500 collapsed grid-acquisition observations. These values are safeguards, not externally validated scientific standards. If support is insufficient, or P50 is not below P90, that season has no usable thresholds and all forecast classifications for it return `no_data`.

## Frozen calibration results

| Season | P50 (°C) | P90 (°C) | Acquisitions | Grids | Observations | Status |
|---|---:|---:|---:|---:|---:|---|
| DJF | 18.8519 | 24.7212 | 40 | 2,400 | 55,091 | Supported |
| MAM | 35.0807 | 42.8132 | 36 | 2,400 | 66,389 | Supported |
| JJA | unavailable | unavailable | 4 | 2,400 | 7,309 | Insufficient acquisition support |
| SON | 26.1133 | 32.9403 | 29 | 2,400 | 46,135 | Supported |

JJA is deliberately unavailable: it has four eligible acquisitions, below the minimum of five. Its diagnostic empirical percentiles are not used for classification. No thresholds were invented or loosened to enable summer results.

The reproducible code is in `src/heat_risk/calibration.py`; run `python -m src.heat_risk.run_heat_risk_v1` to regenerate the CSV/JSON artifacts and historical reference reports from the unchanged annual accepted Landsat files. Source hashes, support counts, temporal rules, definitions, thresholds, and limitations are recorded in `data/app/heat_risk_v1/classification_manifest.json`. The report is `reports/heat_risk_v1/threshold_calibration_report.md`.

## Classification boundaries

- Missing or non-finite predicted LST, unsupported season, or invalid thresholds → `no_data`.
- Predicted LST below P50 → `low`.
- P50 inclusive to below P90 → `moderate`.
- P90 inclusive and above → `high`.

Classification uses full-precision values without rounding, and the target acquisition’s local season—not the forecast issue month. The backend is the only place where categories are calculated; the frontend only displays returned categories.

## Evaluation protocol

After this calibration and methodology are frozen, each supported archived validation prediction can be compared with its retrospective observed LST using the same thresholds and target-acquisition season. Retrospective observed categories are evaluation labels only, never forecast inputs. Repeated horizons and grid cells are not independent temporal evidence; report acquisition-aware metrics and the small number of independent target acquisitions. Validation results must not change thresholds or be presented as final held-out-test performance. The locked test partition remains unopened.

