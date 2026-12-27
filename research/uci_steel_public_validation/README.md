# UCI Steel Public Validation Extension — Khalij iEMS

## Purpose

This reproducible public-data benchmark evaluates short-horizon industrial electricity forecasting and a conservative Scope-2 decision-support scenario. The dataset is from one South Korean steel facility in 2018; it is **not** olefin/PTA plant data and does not establish TRL 5.

## Dataset and provenance

- UCI Machine Learning Repository, dataset 851: Steel Industry Energy Consumption.
- DOI: https://doi.org/10.24432/C52G8C
- Raw file downloaded by the acquisition pipeline: `data/external/uci_steel_851/Steel_industry_data.csv`.
- Licence: CC BY 4.0; attribution in `DATA_LICENSE.md`.
- Records: 35,040; 15-minute observations; 2018-01-01 00:00 through 2018-12-31 23:45.
- Data-quality checks: no missing numeric values, duplicate timestamps, or 15-minute interval gaps.
- SHA-256: `9b1cee6f9cb9cd9df2b95814ca90a9a2ff15b7f5f1fba0fae3c643e82072eacc`.

## Research protocol

- Forecast targets: electricity consumption at 15-minute, 1-hour, and 24-hour horizons.
- Features: usage/reactive-power/power-factor lags (0, 1, 4, 96, 672), rolling statistics, and known-in-advance calendar features.
- Chronological partitions by target time: first 70% training, next 15% validation, final 15% untouched test.
- Candidate learners: Ridge, HistGradientBoosting, LightGBM, and XGBoost.
- Baselines: persistence, daily seasonal, and weekly seasonal.
- Model selection: minimum validation MAE; refit on train+validation; one final test evaluation.
- Metrics: MAE, RMSE, sMAPE, R², and MASE.
- A 500-replicate moving-block bootstrap (96 records per block) compares 1-hour MAE with persistence.

Run from repository root:

```bash
pip install -r research/uci_steel_public_validation/requirements.txt
python research/uci_steel_public_validation/run_benchmark.py
```

The script reads the official downloaded CSV and writes metrics, test predictions, bootstrap interval, carbon-scenario audit and figures to `reports/public_validation/uci_steel_advanced/`.

## Results from the untouched chronological test period

| Horizon | Selected learner | MAE (kWh/record) | RMSE | R² | Persistence MAE |
|---|---|---:|---:|---:|---:|
| 15 min | HistGradientBoosting | 3.921 | 8.042 | 0.933 | 5.056 |
| 1 hour | HistGradientBoosting | 8.061 | 13.907 | 0.801 | 11.628 |
| 24 hours | HistGradientBoosting | 19.045 | 27.067 | 0.246 | 14.427 |

At 1 hour, model MAE improves on persistence by 3.568 kWh per 15-minute record; the day-block bootstrap 95% interval for (model MAE − persistence MAE) is [-4.870, -2.414] kWh. At 24 hours, the selected learner does **not** beat the seasonal/persistence baselines; the extension therefore does not recommend 24-hour model-driven actions.

## Carbon-accounting boundary

The UCI `CO2(tCO2)` column is not used as verified physical emissions ground truth: the UCI variable table documents its unit as ppm while its label suggests tCO2, and its correlation with electricity use is 0.9882. It is excluded from emissions calculations.

For contextual Scope-2 accounting, the script applies 0.507 kg CO2/kWh, the IEA-reported 2018 annual-average Korean generation intensity. This is not an hourly or marginal emissions series. The 5% efficiency-action scenario is an assumption, not a measured intervention. No intraday carbon-shifting benefit or verified emissions reduction is claimed.

The one-hour high-demand alert has precision 0.468, recall 0.664, and F1 0.549 on the test period. It is a decision-support signal requiring operator review, not autonomous control.

## Maturity gate

Before a TRL-5 claim or measured-savings claim, Khalij still needs authorized olefin/PTA historian/meter data, approved site-specific emissions factors, prospective validation on representative plant data, integrated ingestion/model/dashboard testing, operator-reviewed recommendations and measured intervention outcomes. Public steel data do not substitute for that evidence.
