# Dataset register and model placement

| Dataset | Evidence type | Intended Khalij module | Model/analysis | Not valid for |
|---|---|---|---|---|
| UCI Steel 851 | 35,040 real 15-min electricity observations | Electricity forecasting / demand alert | Lag/rolling-feature Ridge, HistGradientBoosting, LightGBM and XGBoost comparison; seasonal baselines and 500-replicate day-block bootstrap | Petrochemical process validation or emissions-factor calibration |
| Zenodo 18644356 | 3,119-row petrochemical plant/process/product carbon inventory; 52 PTA and 27 PX records identified | Carbon intelligence / product-process benchmarking | Component-wise carbon-intensity distributions and PTA/PX comparison | High-frequency forecasting, control, causal savings |
| Zenodo 14059681 | 1,062 refinery plant/process-unit carbon records | Refinery carbon benchmark / abatement scenario analysis | K-means process-profile segmentation and median cluster profiles | Live refinery operations or olefin/PTA dynamics |

Raw data are acquired to `data/external/`; generated outputs are written to `reports/public_validation/`. GitHub Actions retains these as workflow artifacts rather than committing binaries to source control.

Static inventories are not time-series data. Do not train or present dynamic forecasting/control models from these tables. PTA/PX inventory values are cross-sectional reference distributions, not site-specific approved emission factors.
