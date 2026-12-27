# Khalij iEMS — public industrial data validation results

**Execution date:** 2026-12-27  
**Execution host:** connected Windows workstation; Python 3.10.1; pandas 2.2.3; NumPy 2.1.1; scikit-learn 1.5.2; LightGBM 4.1.0; XGBoost 2.0.2.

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

The benchmark reads the official downloaded CSV (the UCI structured feature endpoint omits the date field), validates 35,040 unique strictly 15-minute observations, and builds lag/rolling-statistic features using only information available at forecast origin. Known-in-advance calendar features are used for the target timestamp.

Evaluation: chronological target-time split (70% train / 15% validation / 15% test), four candidate learners (Ridge, HistGradientBoosting, LightGBM, XGBoost), model selection by validation MAE, refit on train+validation, and one held-out test evaluation. Baselines: persistence, daily seasonal and weekly seasonal.

| Horizon | Selected model | Test MAE (kWh) | Test RMSE (kWh) | sMAPE | R² | MASE |
|---|---|---:|---:|---:|---:|---:|
| 15 min | HistGradientBoosting | 3.921 | 8.042 | 14.35% | 0.933 | 0.595 |
| 1 hour | LightGBM | 7.677 | 13.310 | 32.81% | 0.818 | 1.165 |
| 24 hours | XGBoost | 17.103 | 24.191 | 78.23% | 0.398 | 2.609 |

**Baseline interpretation:** at 15 minutes and 1 hour the selected models beat persistence on MAE/RMSE/sMAPE/R². At 24 hours, the local run selected XGBoost; it improves RMSE slightly over weekly seasonality but has higher MAE and much higher sMAPE than the baselines. Hosted CI (Python 3.11.18 with the same pinned package versions) selected LightGBM at 24 hours; its test MAE/RMSE/sMAPE are 17.037/24.328/77.07 versus weekly seasonal 12.834/24.425/39.01. This small validation-selection difference does not change the conclusion: no 24-hour model-driven actions are recommended. A 500-replicate moving-block bootstrap (96 observations/day) for the selected 1-hour LightGBM model's MAE difference versus persistence gives -3.952 kWh with a 95% interval [-5.304, -2.719], favouring the model.

The 1-hour high-demand alert has F1 0.576 (precision 0.544, recall 0.613). An illustrative 5% efficiency-action assumption over forecast-flagged test intervals corresponds to 1,630.82 kWh and 826.83 kg CO2 using the 0.507 kg CO2/kWh annual-average Korean grid factor. These are scenario estimates, not measured interventions; the factor is not hourly or marginal.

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
- `uci_steel_advanced/test_metrics.csv`, `benchmark_summary.json`, `data_quality.json`, `bootstrap_ci_1h.json`, `test_predictions_1h.csv`, `TECHNICAL_RESULTS.md`, and generated figures.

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
Python bytecode compilation for the research scripts passed, and the GitHub Actions workflow YAML parsed successfully. GitHub Actions public-data run #7 completed successfully on commit `eb1e35f` using the pinned forecasting stack; it downloaded the datasets, ran the four-model UCI benchmark, audited 11 CSV/XLSX files and 47 tables, ran refinery clustering and PTA/PX analysis, and uploaded artifact `khalij-public-industrial-data-and-validation` (9.83 MB; retained until 2027-01-26). The hosted run used Python 3.11.18 with NumPy 2.1.1, pandas 2.2.3, scikit-learn 1.5.2, LightGBM 4.1.0 and XGBoost 2.0.2. The separate general CI run #20 failed at repository-wide Ruff lint with 126 existing findings in `app`, `scripts` and `tests`; its test step was skipped. The full local application test suite completed with **103 passed and 3 failed**. The failures are in pre-existing application API/service tests (`test_predict`, `test_carbon_scopes_instant`, `test_predict_under_3_seconds`) and are outside the data-validation files changed here. The data acquisition, audit, clustering and forecasting scripts all executed successfully. The Zenodo direct-download fallback was also exercised with metadata API access deliberately bypassed; all selected files downloaded and passed MD5 verification. These application test failures should be fixed in a separate product-hardening change before claiming a clean full-suite release.
