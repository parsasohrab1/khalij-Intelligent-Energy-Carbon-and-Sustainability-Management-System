# TRL assessment (evidence-based) – iEMS

**Level reached: TRL 4 for the software components, on SYNTHETIC data only.** TRL 5 is not claimed.

## Evidence (re-run 2026-11-04)
`pytest tests` runs **106 tests: 106 passed** (Python 3.13, no Kafka, no database server, no GPU). They cover ingestion, carbon accounting (Scope 1 and 2), ML prediction and what-if services, optimisation and advisory, security and roles, trusted-model rules (temporal hold-out, drift PSI, no fake MAPE), real-time optimisation, ESG/market staging, enterprise operations and the demo dashboard.

When this assessment began, 3 of the 106 tests failed because they had not followed the code (an API test patched a function that had moved to `app.ml.serve`, a carbon test used a reading object without the fields the service now reads, and a service test required a MAPE that the service rightly reports as `None` when no validated model is registered). The tests were updated to the current behaviour; no application code was changed.

## What the tests show and do not show
- They show that each component does what it is designed to do on test inputs and in the Kafka-free demo.
- The ML prediction falls back to a physics calculation when no model has been trained on plant data (`source = physics_fallback`, `trusted = false`, `mape_estimate = None`). No forecast accuracy on a real plant is claimed.
- No real plant, OPC or historian data, no latency measurement under load and no operator study exist in this repository.

## Next steps toward TRL 5
Plant data (one year of one-second or aggregated data for one olefin or PTA unit), a model trained and registered on them with a temporal hold-out, and a measurement of the advisory acceptance rate with operators.

## Update 2026-11-04: verification on the simulator (`research/ems_eval/run.py`)

- Scope 1 and 2 accounting (`app/services/carbon.py`) agrees with hand arithmetic to 0.005 kg CO2 (rounding) over 3600 simulated seconds for each plant.
- **Finding to fix:** the carbon intensity in the prediction result, the what-if result, stored readings and the optimiser comes from `app/services/physics.py::carbon_emission_intensity` (fixed coefficients, clipped to 20-80 kg CO2/t). The dashboard and reports use `compute_scopes` with the configured emission factors. For the same readings the two differ by a factor of 52-96 (about 2150 against 30 kg CO2/t for the olefin unit). In the physics-fallback prediction the total carbon and the carbon intensity in one response disagree by that factor. Not changed here; it needs a decision on which definition is correct and a test that the paths agree.
- ELM hold-out MAPE 0.121% (linear regression 0.120%, training mean 7.196%): the simulator's targets are a near-linear formula of the inputs, so this is not evidence of forecast accuracy (NFR-PER-02 needs plant data).
- Trusted mode refuses training without plant data. Prediction call: p50 0.156 ms, p95 0.406 ms (maximum 7.8 ms over 500 calls) (NFR-PER-01 < 3 s, excludes network and database).
- LSTM was not run (no `torch` in the environment); Kafka, the time-series database and OPC UA were not run.
- Manuscript: `docs/ARTICLE.md`, `docs/article/`.
