# Dataset register and model placement

| Dataset | Evidence type | Intended Khalij module | Model/analysis | Not valid for |
|---|---|---|---|---|
| UCI Steel 851 | Real 15-min electricity time series, 35,040 rows | Electricity forecasting / demand alert | Chronological Ridge/HGB benchmark and seasonal baselines | Petrochemical process validation or emissions-factor calibration |
| Zenodo 18644356 | Petrochemical plant/process/product carbon inventory | Carbon intelligence / product-process benchmarking | Cross-sectional carbon-intensity distributions, process/product comparisons, uncertainty review | High-frequency forecasting, control, causal savings |
| Zenodo 14059681 | Global refinery plant and process-unit decarbonization/cost inventory | Refinery carbon benchmark / abatement scenario analysis | Process-unit emission intensity and mitigation-cost comparison | Live refinery operations or olefin/PTA dynamics |

Data files are acquired to `data/external/`; generated reports are written to `reports/public_validation/`. GitHub Actions retains these as workflow artifacts rather than committing binaries to source control.

No product model should be trained on a static inventory as if it were time-series process data. The inventory datasets are assigned to carbon benchmarking and scenario modules; the UCI time series is assigned to electricity forecasting.
