# BRS – Business Requirements Specification (iEMS)

Derived from `docs/SRS.md` (purpose and scope) and the README capability table; it states the business need that the SRS requirements serve.

## 1. Business problem
Olefin and purified terephthalic acid (PTA) units are the main energy consumers of a petrochemical site. Electricity, steam and fuel gas are bought and metered, but energy intensity per product and the carbon footprint (Scope 1 and 2) are usually computed after the fact, by hand and per period. Savings and decarbonisation decisions are therefore late and hard to audit.

## 2. Business objectives
| ID | Objective | Served by (SRS) |
|----|-----------|-----------------|
| BO-1 | See energy intensity and carbon footprint of each unit and product while it happens | R-GEN-01..03, FR-CAR-03 |
| BO-2 | Produce Scope 1 and 2 carbon reports daily, monthly and annually without manual work | R-GEN-04, FR-CAR-01 |
| BO-3 | Forecast energy consumption and test what-if scenarios before changing operation | FR-ML-01..03 |
| BO-4 | Receive savings recommendations that an operator approves explicitly before anything is applied | FR-OPT-01/02, Advisory to Action |
| BO-5 | Keep the system secure, auditable and available (roles, two-factor for settings, monitoring) | NFR-SEC-01, NFR-REL-01 |

## 3. Stakeholders
Plant operators and shift leaders (live console, advisories), energy and sustainability engineers (reports, scenarios), plant management (savings and carbon targets), IT and security (deployment, access).

## 4. Scope
In scope: olefin and PTA units, one-second energy data, carbon accounting (Scope 1 and 2), forecasting, advisory optimisation with operator approval. Out of scope: automatic closed-loop control without operator approval; certification of emission data for regulatory submission.

## 5. Business constraints and assumptions
- Real plant data are not part of the repository; the demonstration mode uses a synthetic one-second stream.
- Forecast accuracy figures are reported only for models trained on plant data with a temporal hold-out; without such a model the service reports no accuracy (it does not invent one).
- A patent attorney must review before any publication of method details.

## 6. Success measures (to be confirmed on plant data)
Reduction of energy intensity per tonne of product, time to produce a carbon report, share of advisories accepted by operators, forecast error on a temporal hold-out.
