# Public-data validation track — UCI Steel Industry Energy Consumption

This track adds a reproducible, leakage-aware forecasting benchmark to Khalij iEMS. It is a **public external benchmark**, not evidence that the UCI data came from Khalij, an olefin unit, or a PTA unit.

## Dataset provenance
- Source: https://archive.ics.uci.edu/dataset/851/steel+industry+energy+consumption
- DOI: https://doi.org/10.24432/C52G8C
- Attribution: Sathishkumar V. E., Shin, & Cho (2021), *Steel Industry Energy Consumption*.
- License: CC BY 4.0; preserve attribution.
- Records: 35,040; 15-minute observations in 2018 from a South Korean steel-industry site.

The UCI variable table labels CO2(tCO2) in ppm. This benchmark excludes that field from model inputs and carbon calculations.

## Reproduce
First acquire the datasets:
```bash
pip install -r research/data_acquisition/requirements.txt
python research/data_acquisition/download_public_datasets.py --output-dir data/external
```

Then run the benchmark:
```bash
pip install -r research/uci_steel_validation/requirements.txt
python research/uci_steel_validation/run_benchmark.py --output-dir reports/public_validation/uci_steel
```

The benchmark reads the official downloaded `Steel_industry_data.csv` (including its date column), validates 35,040 records and strict 15-minute cadence, constructs future targets at 15-minute/1-hour/24-hour horizons, and performs chronological target-time evaluation.

## Evaluation controls
- Target timestamps determine chronological split (70% / 15% / 15%).
- Candidate models: Ridge and HistGradientBoostingRegressor.
- Baselines: persistence, daily seasonal and weekly seasonal.
- Select on validation MAE, refit on train+validation, evaluate once on held-out test.
- Predictors are values available at forecast origin plus calendar variables known at origin. No future measurements or Load_Type are used.
- CO2 is excluded from predictors and emissions calculations.
- Metrics: MAE, RMSE, sMAPE, R² and MASE.
- JSON metadata records package versions, source-file hash and split boundaries.

## Interpretation boundary
A public steel-site benchmark supports the generic short-horizon electricity-forecasting component. It does not validate petrochemical process variables, steam/fuel emissions, site-specific carbon factors, OPC-UA connectivity, operator workflow, or realized savings. Those require representative olefin/PTA data and a relevant-environment test.

Latest executed outputs and interpretation: `docs/PUBLIC_DATA_VALIDATION_RESULTS_2026-12-27.md`.
