# Khalij iEMS — public industrial data validation results

**Execution date:** 2026-12-27  
**Execution host:** connected Windows workstation; Python 3.10.1; pandas 2.2.3; NumPy 2.1.1; scikit-learn 1.5.2.

## 1. Acquisition completed

The acquisition script downloaded 10 selected Zenodo files plus the UCI CSV and ZIP archive (12 dataset/archive files) into `data/external/`; the folder contains 13 files including the manifest. The manifest records source DOI, license, byte size, SHA-256 and Zenodo MD5 checksums. No selected Zenodo file was missing.

| Dataset | Downloaded content | Intended placement |
|---|---|---|
| UCI Steel Industry Energy Consumption, DOI 10.24432/C52G8C | 35,040 rows, 11 columns, 15-minute cadence | Electricity forecasting benchmark |
| China petrochemical facility/process CO2 inventory, DOI 10.5281/zenodo.18644356 | 3,119-row plant/product/process workbook and supplementary tables/CSVs | Carbon-intensity and process/product benchmark |
| Global refinery plant/process-unit decarbonization, DOI 10.5281/zenodo.14059681 | 1,062-row refinery process-unit workbook and supporting tables | Refinery carbon-profile benchmark and exploratory clustering |

The selected raw datasets occupy approximately 19.97 MB. The files were also copied to the user's existing local product clone under:

`data/raw/public_industrial_datasets_20261227/`

This placement was additive; existing local `main` changes were not overwritten.

## 2. UCI electricity forecasting — executed

The downloaded CSV was used directly. The original UCI package endpoint omits the date field from its structured feature table, so the benchmark loader was corrected to read the official downloaded CSV and parse its date column. The run validated exactly 35,040 unique, strictly 15-minute observations.

Evaluation: chronological target-time split (70% train / 15% validation / 15% test), model selection by validation MAE, refit on train+validation, one held-out test evaluation. Candidate models: Ridge and HistGradientBoostingRegressor. Baselines: persistence, daily seasonal and weekly seasonal.

| Horizon | Selected model | Test MAE (kWh) | Test RMSE (kWh) | sMAPE | R² | MASE |
|---|---|---:|---:|---:|---:|---:|
| 15 min | HistGradientBoosting | 4.765 | 9.479 | 18.75% | 0.908 | 0.722 |
| 1 hour | HistGradientBoosting | 8.389 | 14.742 | 39.44% | 0.776 | 1.270 |
| 24 hours | HistGradientBoosting | 13.512 | 21.659 | 59.93% | 0.518 | 2.041 |

**Baseline interpretation:** at 15 minutes the model beats persistence on MAE/RMSE/R² but not sMAPE. At 1 hour it beats persistence on MAE/RMSE/R² but not sMAPE. At 24 hours it beats persistence but does not beat the weekly seasonal baseline on MAE/RMSE. Therefore the model is promising for short horizons but is not uniformly superior across metrics/horizons. Keep model selection horizon-specific and report all metrics.

## 3. Petrochemical PTA/PX carbon-intensity benchmark — executed

The downloaded China petrochemical inventory contains 79 records with product abbreviation PTA or PX: 52 PTA and 27 PX. Reported cross-sectional carbon-intensity statistics:

| Product | Records | Median carbon intensity (t CO2/t product) | Mean |
|---|---:|---:|---:|
| PTA | 52 | 0.5022 | 0.4825 |
| PX | 27 | 1.7359 | 1.7292 |

These are inventory-level reference distributions, not validated emission factors for a specific Iranian petrochemical site. Product boundaries, technology, source coverage and uncertainty must be checked before using them in a customer-facing comparison. The raw rows and component-wise distributions are retained in the audit outputs.

## 4. Global refinery carbon-profile clustering — executed

K-means clustering was fitted to six standardized process/emissions variables from 1,062 refinery records. The exploratory search over k=2..6 selected k=6 by silhouette score (0.8073). Cluster assignments, cluster medians and candidate scores are saved under `reports/public_validation/inventory_audit/`.

This is descriptive unsupervised segmentation only. It is not a causal taxonomy, a plant recommendation, or a mitigation-savings estimate. Stability testing and domain review are required before exposing cluster labels as product recommendations.

## 5. Data audit

The audit profiled 11 downloaded CSV/XLSX files and 47 sheets/tables. Outputs include:
- `inventory_data_audit.json`: sheet dimensions, columns, missingness and summary statistics.
- `inventory_sheet_index.csv`: compact table index.
- `pta_px_carbon_intensity_benchmark.csv` and `pta_px_source_rows.csv`.
- `refinery_carbon_profile_clusters.csv`, `refinery_cluster_medians.csv`, `refinery_cluster_selection.csv`.
- `inventory_model_results.json`.
- `uci_steel/test_metrics.csv` and `uci_steel/run_metadata.json`.

## 6. Khalij product placement

| Khalij module | New evidence/asset | Safe product use |
|---|---|---|
| Electricity forecasting | UCI 15-minute steel series and benchmark outputs | External forecast validation; horizon-specific model selection |
| Carbon intelligence / product-process benchmark | China petrochemical plant/process inventory | PTA/PX reference ranges and component comparisons |
| Refinery carbon benchmark | Global refinery process-unit emissions dataset | Process-profile comparison and exploratory segmentation |

Raw source files remain in `data/external/` for reproducibility and are published as workflow artifacts rather than committed to Git history. In the user's local clone they are copied to `data/raw/public_industrial_datasets_20261227/`.

## 7. TRL status — boundary remains

This execution materially improves public-data validation and creates reproducible model/audit evidence. It does **not** establish TRL 5 for olefin/PTA operations. The public time series is from a steel site; the petrochemical/refinery inventories are static/cross-sectional. The remaining TRL-5 gate is an integrated Khalij prototype test in a relevant or high-fidelity simulated olefin/PTA environment using representative historian/OPC-UA data, approved site emission factors, realistic interfaces and witnessed operator acceptance.

No measured energy or carbon savings are claimed. OPC-UA write/control remains outside this public-data experiment.

## 8. Software test note
Python bytecode compilation for the research scripts passed, and the GitHub Actions workflow YAML parsed successfully. GitHub Actions run #3 (`Public industrial data acquisition and validation`) completed successfully on commit `945ede5`; it downloaded the datasets, ran the benchmark, audited the inventories, ran clustering and uploaded artifact `khalij-public-industrial-data-and-validation` (9.17 MB; retained until 2027-01-26). The separate general CI run #16 failed at repository-wide Ruff lint with 126 existing findings in `app`, `scripts` and `tests`; its test step was skipped. The full local application test suite completed with **103 passed and 3 failed**. The failures are in pre-existing application API/service tests (`test_predict`, `test_carbon_scopes_instant`, `test_predict_under_3_seconds`) and are outside the data-validation files changed here. The data acquisition, audit, clustering and forecasting scripts all executed successfully. The Zenodo direct-download fallback was also exercised with metadata API access deliberately bypassed; all selected files downloaded and passed MD5 verification. These application test failures should be fixed in a separate product-hardening change before claiming a clean full-suite release.
