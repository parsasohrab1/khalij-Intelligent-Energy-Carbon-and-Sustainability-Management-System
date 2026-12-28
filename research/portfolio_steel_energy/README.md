# Hour-ahead electricity load benchmark — 2026-12-28

Remediation evidence for Applied Energy manuscript APEN-D-26-33173; this is a research module, not a released control integration or a carbon-savings study.

## Reproduce from original measured data

UCI Steel Industry Energy Consumption (dataset 851), DOI 10.24432/C52G8C, CC BY 4.0: https://archive.ics.uci.edu/dataset/851/steel+industry+energy+consumption. Official archive:
```sh
mkdir -p research-data/portfolio-steelmind/official
curl -fL 'https://archive.ics.uci.edu/static/public/851/steel+industry+energy+consumption.zip' -o research-data/portfolio-steelmind/source.zip
unzip -o research-data/portfolio-steelmind/source.zip -d research-data/portfolio-steelmind/official
python -m pip install numpy==2.3.5 pandas==2.2.3 scikit-learn==1.8.0 joblib
python research/portfolio_steel_energy/run.py research-data/portfolio-steelmind/official/Steel_industry_data.csv --out research-data/portfolio-steelmind/model_outputs
```
The official 35,040-row CSV was downloaded, extracted, verified by SHA-256 and used to train three models. Code and results are versioned; raw data and fitted weights are regenerated locally rather than embedded in Git. Respect dataset attribution.

## Result
Chronological split: January–August training, September selection, October calibration, November–December held-out test (1,464 hourly observations). Only past load and calendar data are inputs; both contemporaneous load-derived variables and CO2 excluded. ExtraTrees selected on September MAE. Test MAE 19.59 kWh versus 41.12 last hour, 54.03 last day and 48.19 last week; RMSE 39.04 kWh, WAPE 19.69%; paired week-block bootstrap difference from weekly baseline [-34.71, -22.82] kWh. 95% nominal empirical interval coverage 96.86%, with large half-width 111.92 kWh; peak warning recall 0.60 and precision 0.773. All candidates and baselines are in results.json.

## Limits and gate
One historical facility/year, no independent facility or live historian. Public load forecasting does not establish actual carbon savings, causality, or relevant-environment validation. Need representative deployment replay, measured carbon intensity and tariffs, operator acceptance and control safety integration before TRL-5 sign-off.
