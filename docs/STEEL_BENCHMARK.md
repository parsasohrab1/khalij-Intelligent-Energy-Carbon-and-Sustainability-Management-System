# Steel electricity forecast — measured-data benchmark (2026-12-28)

**Research readiness: TRL 4 at most; TRL 5 remains a target.** This module tests FR-ML-02 (next-hour energy prediction) on independent chronological periods of one real steel site, not on the target olefin/PTA facility. It does not write to OPC, alter plant controls, promote a production model, or assert measured emissions savings. The actual iEMS API and live model registry remain unchanged.

## Dataset and attribution

Sathishkumar V E, Changsun Shin, Yongyun Cho (2021). *Steel Industry Energy Consumption* [Dataset]. UCI Machine Learning Repository. DOI: [10.24432/C52G8C](https://doi.org/10.24432/C52G8C); [dataset page](https://archive.ics.uci.edu/dataset/851/steel+industry+energy+consumption). Licensed CC BY 4.0: https://creativecommons.org/licenses/by/4.0/. The original UCI zip is unmodified. Download URL: https://archive.ics.uci.edu/static/public/851/steel+industry+energy+consumption.zip . Zip SHA-256: d82d28b33780ff1582507fcf08ae764ff648af459d58234370c551e62aadeaef; original CSV SHA-256: 9b1cee6f9cb9cd9df2b95814ca90a9a2ff15b7f5f1fba0fae3c643e82072eacc.

35,040 unique 15-minute records in 2018. The original source groups midnight records at the end of each labelled date. We retain the reported timestamps and stably sort them before constructing features; midnight attribution uncertainty is a limitation. No missing timestamps after sorting. The target is the total kWh over the next 4 readings. Inputs are historical energy readings and deterministic calendar features only. Same-time power factors, load classification, future usage and the provided CO2 field are excluded from predictors.

## Reproduce from repository root
```bash
python -m pip install -r requirements-steel-benchmark.txt
python -m app.ml.steel_benchmark
python -m unittest discover -s tests -p test_steel_benchmark.py -v
```

The test is Nov–Dec 2018, 5,852 hourly forecast origins. Earlier partitions are Jan–Jun (train), Jul–Aug (selection), Sep–Oct (calibration); horizon crossing is excluded at boundaries. Four model candidates were compared on the selection set, then the winning model was refitted on train + selection. No test tuning. Repeated rolling origins are dependent observations, not independent samples.

| Model | Test MAE (kWh) | Test RMSE (kWh) | Test WAPE |
|---|---:|---:|---:|
| HGB, 31 max leaves | 17.164 | 33.221 | 17.24% |
| Last reading × 4 | 31.814 | 66.426 | 31.96% |
| Previous day, corresponding 4 readings | 53.938 | 99.344 | 54.18% |
| Previous week, corresponding 4 readings | 47.994 | 89.852 | 48.21% |

Paired seven-day circular block bootstrap of mean daily absolute error differences gives mean improvement 14.62 kWh; percentile range 10.53–18.43 kWh (2,000 resamples, 61 days). This is within-site sensitivity only. Empirical 90% residual interval: 92.04% observed test coverage, average width 94.38 kWh. Daily maximum residual calibration: 96.72% of test days have all eligible forecast origins covered; mean pointwise width 292.02 kWh. Neither is a universal guarantee. Weekend WAPE (26.65%) is substantially worse than weekdays (15.84%).

A saved joblib model, exact software versions, checksums, and replay predictions are in `data/models/steel_benchmark/`. Never deserialize an untrusted joblib artifact. The replay function accepts contiguous measured 15-minute histories and optionally a user-provided carbon intensity scenario factor in kgCO2e/kWh; outputs are not measured emissions or savings.

## TRL 5 exit criteria
- Target olefin/PTA historian (including feed, steam, fuel, energy, production and tag definitions) with independent temporal/plant validation;
- Data-quality and missingness stress tests, alternative midnight interpretation sensitivity, plant baselines, out-of-domain and drift evaluation;
- Replay/OPC-UA integration with a representative environment, documented performance and independent operator review;
- A real emissions-factor source with time/location scope and documented energy decisions, before carbon-effect claims.
No operational controls or submissions authorized by this benchmark alone.
