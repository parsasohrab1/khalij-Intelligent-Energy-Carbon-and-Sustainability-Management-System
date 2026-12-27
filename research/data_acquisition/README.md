# Real industrial datasets for Khalij iEMS

This acquisition track adds public, provenance-preserving datasets that complement the UCI steel time series.

## Dataset A — UCI steel electricity time series
- DOI: 10.24432/C52G8C
- URL: https://archive.ics.uci.edu/dataset/851/steel+industry+energy+consumption
- 35,040 real 15-minute observations from DAEWOO Steel Co. Ltd., Gwangyang, South Korea.
- CC BY 4.0.
- Use: short-horizon electricity forecasting and load-alert model validation.
- Not a petrochemical dataset. The UCI CO2(tCO2) field is documented in ppm and must not be used as a physical emissions factor.

## Dataset B — Facility-level petrochemical CO2 inventory
- DOI: 10.5281/zenodo.18644356
- URL: https://zenodo.org/records/18644356
- Dataset describes plant-level emissions, production, carbon intensities, feedstocks, product categories, processes, technologies and interconnected product chains in China's petrochemical sector.
- License shown by Zenodo: Apache License 2.0.
- Use: process/product-level carbon-intensity benchmarking and cross-sectional analytics.
- Limitation: this is an inventory, not a 15-minute operational historian stream. It cannot train a dynamic process-control or short-term energy forecasting model.

## Dataset C — Global oil refinery plant/process-unit decarbonization
- DOI: 10.5281/zenodo.14059681
- URL: https://zenodo.org/records/14059681
- Includes plant-level decarbonization pathways, mitigation costs, and process-unit-based carbon emissions data.
- CC BY 4.0.
- Use: refinery process-unit carbon benchmarking, scenario analysis and mitigation-cost comparison.
- Limitation: static/cross-sectional inventory and pathway data, not live unit historian data.

## Acquisition and placement
Run `python research/data_acquisition/download_public_datasets.py --output-dir data/external`.
The GitHub Actions workflow `public-data-validation.yml` downloads these sources into a temporary runner and publishes a provenance manifest, downloaded data and benchmark outputs as a workflow artifact. Large data binaries are intentionally not committed to Git history; they are stored as versioned run artifacts to preserve repository size and licensing attribution.

## Evidence boundary
These public datasets improve public-data validation and carbon benchmark coverage. They do not establish TRL 5 for an olefin/PTA deployment. That requires an integrated test in a relevant environment using representative historian data and witnessed operator acceptance.
