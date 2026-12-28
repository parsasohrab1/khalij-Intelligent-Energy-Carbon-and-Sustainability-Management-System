# An Intelligent Energy and Carbon Management Platform for Petrochemical Plants: Software Architecture and a Verification on Simulated Data
Mohammad Parsa Sohrabi · Parsa International Group, Istanbul, Türkiye · Petro Pala Toos · oil.ms.sohrabi@gmail.com


## Abstract
Olefin and purified terephthalic acid (PTA) units are among the largest energy consumers of a petrochemical site, but energy intensity and Scope 1 and Scope 2 carbon emissions are usually computed afterwards, by hand and per period. We describe a software platform that takes one-record-per-second energy data (OPC UA or a Kafka-independent simulator) into a time-series store, computes Scope 1 and 2 emissions from configured emission factors, forecasts energy use with Extreme Learning Machine and LSTM models trained on real or virtual samples, simulates what-if scenarios and produces optimisation advice that an operator must approve explicitly before anything is applied. Access uses roles and two-factor authentication for settings. We verified the software on its own simulator, because no plant data were available. The 106 unit tests pass. Scope 1 and 2 totals agree with hand arithmetic to within 0.005 kg CO2 over 3600 simulated seconds per plant. However, the carbon intensity used by the forecasting and what-if services comes from a fixed placeholder formula and is 54 to 96 times smaller than the accounting value (about 30 against 2148 kg CO2 per tonne for the olefin unit); the two paths must be reconciled before any carbon figure from the forecasting path is used. The ELM reached a hold-out MAPE of 0.121%, the same as ordinary linear regression (0.12%), because the simulator's targets are a near-linear formula of the inputs; this shows that the pipeline learns the simulator and is no evidence of forecast accuracy on a plant. In trusted mode the platform refuses to train without plant data, and a prediction call took 0.406 ms at the 95th percentile. The LSTM could not be exercised for lack of a deep-learning library. The platform is at technology readiness level 4 for its components; validation with plant measurements is the next step.

Keywords: energy management; carbon accounting; petrochemical; forecasting; software verification


## 1. Introduction
Energy is a large share of the operating cost of olefin and purified terephthalic acid (PTA) units, and their direct and indirect greenhouse-gas emissions are reported under the Greenhouse Gas Protocol as Scope 1 (fuel combustion on site) and Scope 2 (purchased electricity) (WRI and WBCSD, 2004). Emission factors for fuels come from national-inventory guidance (IPCC, 2006). Monitoring tools exist, but a gap often remains between high-frequency plant data and the period reports that management and auditors see.

Forecasting energy use in a plant is hampered by small samples of good operating data. Fast learners such as the Extreme Learning Machine (ELM) (Huang et al., 2006) and recurrent networks (Hochreiter and Schmidhuber, 1997) are common choices, and virtual sample generation by Monte Carlo sampling (Metropolis and Ulam, 1949) or particle swarm optimisation (Kennedy and Eberhart, 1995) is a way to enlarge them. This paper describes a platform that combines these parts with an operator-approved advisory loop, and reports how far the software could be verified without plant data. We chose to include the checks that expose problems, because a platform description that lists functions says little about whether they agree with each other.


## 2. Platform
Data. Sensor readings (electricity power, fuel-gas flow, steam flow, feed flow, reactor temperature and pressure) arrive at one record per second from an OPC UA client or, in demonstration mode, from a simulator, with quality codes and a freshness check. A time-series store holds raw and aggregated data. Apache Kafka carries the stream in production; a Kafka-free mode serves the demonstration.

Carbon accounting. For a reporting window, the service multiplies mean hourly rates by the duration and by per-plant emission factors read from a versioned file: Scope 1 is fuel-gas volume times its factor plus steam times its factor, Scope 2 is electricity in kWh times its factor, and the carbon intensity is the sum divided by the product mass. The factors in the repository are labelled placeholders to be replaced by verified local values. Daily, monthly and annual reports are produced on a schedule, with export files and an assurance module.

Forecasting and what-if. Models forecast energy use and carbon for the next 60 minutes. The ELM is a single hidden layer with random input weights and output weights from a pseudo-inverse; the LSTM uses a deep-learning library when it is installed. Virtual samples can be added by Monte Carlo or particle-swarm sampling. A registry stores versions. In trusted mode, which is switched on when the platform is connected to a plant, the platform trains only on plant data with a temporal hold-out, does not use virtual samples unless allowed, and refuses to report an accuracy for a model that does not exist. When no model has been trained, the service falls back to a physics formula and labels the result as untrusted.

Optimisation and operation. The optimisation engine compares low-efficiency and high-efficiency operating points and proposes changes to key variables. Recommendations are recomputed every 10 seconds for display and placed in a proposal queue every 120 seconds; an operator must accept, approve and apply each one, and every step is recorded. Authentication uses roles with two-factor authentication for changes to settings.


## 3. Verification design
The platform was run in demonstration mode on Linux with Python 3.13, without Kafka, a database server or a GPU. Four checks were written as a script (research/ems_eval/run.py) that uses the platform's own code. (A) Scope 1 and 2 values from the accounting service were compared with hand arithmetic from the same readings and factors for 3600 simulated seconds of each plant, and the carbon intensity of the accounting service was compared with the carbon intensity used by the forecasting and what-if services. (B) An ELM was trained on the first 80% and tested on the last 20% of 2000 simulated samples and compared with a baseline that predicts the training mean and with ordinary linear regression; the metric is the mean absolute percentage error (MAPE) averaged over the two targets. (C) Trusted mode was switched on and training was requested without plant data. (D) The time of 500 prediction calls with a trained ELM was measured on the same host. The unit-test suite was also run.

Important property of the simulator. The simulated targets (energy intensity and carbon intensity) are computed by a deterministic formula from the same five inputs that the models receive, plus 0.5% multiplicative noise on the inputs. A model that learns well on these data has learned the formula.


## 4. Results
Unit tests. All 106 tests pass. They cover ingestion, carbon accounting, prediction and what-if services, optimisation and advisory, security and roles, the trusted-model rules, real-time optimisation, market staging, enterprise operations and the demonstration dashboard. When this verification began, three of the 106 failed because the tests had not followed the code; they were updated and no application code was changed.

Scope 1 and 2 accounting. The accounting service agreed with hand arithmetic to within 0.005 kg CO2 (rounding) for both plants (Table 1). The carbon intensity in the prediction result, in the what-if result, in the stored readings and in the optimiser is computed by a different, fixed formula that does not use the emission factors, and it was far smaller than the accounting value for the same readings. The dashboard and the reports use the accounting service. In the physics-fallback prediction both appear in one response: the total carbon comes from the accounting service and the carbon intensity from the fixed formula.

| Plant | Readings | Largest difference to hand arithmetic (kg CO2) | Accounting intensity, mean (kg CO2 per t) | Forecasting-path intensity, mean (kg CO2 per t) | Ratio, range |
|---|---|---|---|---|---|
| olefin | 3600 | 0.005 | 2147.5 | 29.8 | 54.4–96.4 |
| pta | 3600 | 0.005 | 2351.1 | 33.4 | 52.0–90.0 |

Table 1. Scope 1 and 2 accounting against hand arithmetic, and the carbon intensity of the accounting path against that of the forecasting path (simulated readings; factors 'ipcc-placeholder-2026.1').

Forecast on a temporal hold-out. The ELM had a MAPE of 0.121% on 400 hold-out samples after training on 1600 (Table 2). Ordinary linear regression gave 0.12%, and the training-mean baseline 7.196%. The criterion of a MAPE below 5% in the requirements is therefore met by a large margin, and it would be met by a linear model.

| Model | MAPE on hold-out (%) |
|---|---|
| ELM (48 hidden units) | 0.121 |
| Linear regression | 0.12 |
| Training mean | 7.196 |

Table 2. Hold-out error on simulated data (last 20% of 2000 samples; mean over two targets).

Trusted mode and latency. With trusted mode on and no plant data, training was refused with the message 'Trusted mode requires a DB session with plant readings; synthetic disabled'. A prediction call with the trained ELM took 0.156 ms at the median and 0.406 ms at the 95th percentile (maximum 7.792 ms, 500 calls), against a requirement of 3 s; this excludes the network and the database.

Not run. The LSTM was not exercised because the deep-learning library is not installed in the test environment (the unit tests use a fallback). The Kafka path, the time-series database, the OPC UA connection to a real server and the market integration were not run.


## 5. Discussion and limitations
The accounting code is correct for its stated formula. The more important result is the inconsistency: a user who reads the dashboard sees a carbon intensity of about two thousand kg CO2 per tonne, while the prediction, what-if and optimiser values are near thirty for the same readings, because that path was written against a placeholder relationship and does not use the configured factors. In the fallback prediction the total carbon and the carbon intensity in the same response disagree by the same factor. Which of the two is right depends on units and on the factors, and neither is validated against a plant; what is certain is that they cannot both describe the same quantity. The paths should be reconciled by deriving the forecast targets from the same factors as the accounting, and a test should assert that they agree.

The small error of the ELM shows that the training, registry and serving code work together; it does not show forecast skill, since the targets are a formula of the inputs and a linear model does as well. The requirement of an error below 5% should be re-tested on plant data with a temporal hold-out and a naive baseline such as the previous hour.

Limits. All data are simulated. Emission factors are placeholders. Latency is measured on one host without network or database. The LSTM, Kafka, the time-series database and the plant connection were not run. No operator study has been done, so the usefulness of the advice and the acceptance rate are unknown. The platform supports decisions and does not capture carbon.

Next steps. Reconcile the two carbon-intensity paths and add the agreement test; obtain one year of data from one olefin or PTA unit under a data-use agreement; train and register ELM and LSTM models with a temporal hold-out and compare them with naive baselines; replace the placeholder factors by verified site factors; and measure the share of advisories that operators accept.


## 6. Conclusion
The platform brings monitoring, Scope 1 and 2 accounting, forecasting, what-if analysis and operator-approved advice into one workflow, and its parts pass 106 unit tests on simulated data. Verification found that the accounting path is arithmetically correct, that the carbon figure of the forecasting path is on a different scale and has to be reconciled, and that the forecast error on simulated data says nothing about plant accuracy. The components are at technology readiness level 4.


## Implementation and reproducibility
The study is the repository khalij-Intelligent-Energy-Carbon-and-Sustainability-Management-System. The verification script is research/ems_eval/run.py with output research/ems_eval/results.json (run on 2026-11-04, Linux, Python 3.13, PYTHONPATH set to the repository root). Unit tests: pytest tests.


## Data and code availability
All data are produced by the repository's simulator. The code is the author's private repository and is available on request.


## Declarations
Author contributions: the author designed the study, wrote the code, ran the experiments, analysed the results and wrote the manuscript.

The author received no specific external funding for this work.

Competing interests: The author is the founder and chief executive of Petro Pala Toos, which develops industrial AI products and has filed patent applications in related application areas. No claim of those applications is disclosed, implemented or evaluated in this paper; all methods used here are standard published components.


## References
- Hochreiter, S. and Schmidhuber, J. (1997) Long short-term memory. Neural Computation, 9(8), 1735–1780.
- Huang, G.-B., Zhu, Q.-Y. and Siew, C.-K. (2006) Extreme learning machine: theory and applications. Neurocomputing, 70(1–3), 489–501.
- IPCC (2006) 2006 IPCC Guidelines for National Greenhouse Gas Inventories, Volume 2: Energy. IGES, Japan.
- Kennedy, J. and Eberhart, R. (1995) Particle swarm optimization. Proceedings of the IEEE International Conference on Neural Networks, 4, 1942–1948.
- Metropolis, N. and Ulam, S. (1949) The Monte Carlo method. Journal of the American Statistical Association, 44(247), 335–341.
- WRI and WBCSD (2004) The Greenhouse Gas Protocol: A Corporate Accounting and Reporting Standard, revised edition. World Resources Institute and World Business Council for Sustainable Development.
