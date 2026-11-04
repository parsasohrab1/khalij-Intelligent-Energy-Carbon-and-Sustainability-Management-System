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
