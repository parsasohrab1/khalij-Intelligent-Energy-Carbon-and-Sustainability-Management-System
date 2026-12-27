# Khalij iEMS — TRL-5 evidence plan and current assessment

**Assessment date:** 2026-12-27  
**Target application:** energy/carbon decision support for olefin and PTA petrochemical units.

TRL 5 requires integrated component/subsystem validation in a relevant or high-fidelity simulated environment with realistic support elements and documented performance.

## Current repository evidence
The repository contains a FastAPI application, TimescaleDB/Redis/Kafka paths, OPC-UA ingestion modules, energy/carbon APIs, ELM/LSTM prediction, model registry/training/drift logic, optimization and what-if services, advisory approval/apply workflow, RBAC/2FA elements, monitoring configuration, Docker profiles and automated tests.

This is meaningful software integration evidence, but **not proof of TRL 5**. The README documents demo feeder, default development credentials and memory fallback. The SRS contains an illustrative synthetic-data generator. These must remain labelled demo/synthetic and must not be presented as plant validation.

## Public real-data validation
A reproducible four-model benchmark is provided in research/uci_steel_public_validation/. It evaluates the downloaded UCI steel electricity dataset (35,040 records, 15-minute cadence) with lag/rolling features, chronological splits, seasonal baselines and a day-block bootstrap. The additional Zenodo petrochemical and refinery inventories support cross-sectional PTA/PX carbon-intensity comparisons and exploratory refinery clustering. These public datasets validate only generic electricity forecasting and external carbon benchmarks; they do not validate olefin/PTA dynamics or prove carbon savings. The UCI CO2 field is excluded because its listed unit is ppm.

## TRL-5 exit evidence
| Area | Required artifact/test | Status |
|---|---|---|
| Relevant environment | Olefin/PTA unit boundary, tags, ranges, sampling, operating modes, interfaces and data-quality rules approved by plant engineering | Open |
| Representative data | De-identified historian/OPC-UA export with provenance, units, calibration status and coverage; electricity, fuel, steam, feed and process conditions | Open |
| Integrated prototype | API, time-series store, ingestion adapter, forecasting, carbon calculations and operator advisory UI deployed as one reproducible stack | Modules present; relevant-environment run not evidenced |
| Interface validation | OPC-UA simulator or plant mirror with realistic tags, units, timestamps, quality codes, stale-data and reconnect scenarios | Partial code; test evidence needed |
| Model validation | Time-based split on representative plant data; compare persistence/seasonal baselines; report error, residual and drift checks | Public benchmark script added; plant validation open |
| Carbon accounting | Versioned site-specific Scope 1/2 factors, source, effective dates, unit conversions, uncertainty and reconciliation | Framework present; plant approval open |
| Operator workflow | Advisory, simulation, operator approval, dry-run/apply boundary, audit and impact measurement | Modules present; witnessed test open |
| Reliability/security | Soak/restart/reconnect test, RBAC matrix, secrets review, backup/restore and monitoring evidence | Config/tests present; execution evidence open |
| Acceptance | Signed test protocol, logs, deviations, corrective actions and end-user acceptance | Open |

## Guardrails
1. Keep synthetic/demo mode disabled in any evidence run intended to support TRL claims.
2. Do not claim measured savings from forecasts or hypothetical scenarios.
3. Do not claim public steel data are Khalij or petrochemical plant data.
4. Do not use the UCI CO2 column as a physical emissions factor or target.
5. Keep OPC write disabled by default; setpoint application requires approval and audit.
6. Do not label the product TRL 5 until the relevant-environment test package is executed and reviewed.

## Field-validation data request
Request 4–12 weeks of time-aligned historian data (15-minute or finer), tag dictionary, instrument units and quality flags, calibration status, production/feed rate, electricity import meter, fuel and steam meters, approved emission factors, operating-state/event logs, and a read-only OPC-UA endpoint or sanitized replay. Define train/test periods before model fitting. Test against a historian replay or plant mirror, not a live-control experiment.

## Honest current rating
**Software integration maturity:** advanced prototype architecture.  
**Public real-data evidence:** reproducible benchmark track added; run artifacts must be generated and independently checked.  
**Formal TRL-5 claim:** not yet substantiated for the olefin/PTA target environment because plant historian validation, integrated relevant-environment testing and signed end-user acceptance are not evidenced.
