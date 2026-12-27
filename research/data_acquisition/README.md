# Real industrial datasets for Khalij iEMS

This acquisition track downloads public, provenance-preserving datasets and profiles them for appropriate Khalij modules.

## Curated sources

- **UCI Steel Industry Energy Consumption** — DOI 10.24432/C52G8C; 35,040 real 15-minute observations from a South Korean steel site; CC BY 4.0. Use for generic electricity forecasting, not petrochemical validation. UCI labels CO2(tCO2) in ppm; exclude it from physical emissions accounting.
- **China petrochemical facility/process CO2 inventory** — DOI 10.5281/zenodo.18644356; facility, product, process, energy, production and carbon-intensity inventory. The downloaded workbook contains PTA and PX records. Use for cross-sectional product/process carbon benchmarks, not temporal forecasting.
- **Global refinery plant/process-unit decarbonization dataset** — DOI 10.5281/zenodo.14059681; 1,062 refinery process-unit records and supporting scenario tables. Use for refinery process carbon benchmarking and exploratory segmentation.

## Reproduce the acquisition and analysis

```bash
pip install -r research/data_acquisition/requirements.txt
pip install -r research/uci_steel_public_validation/requirements.txt
python research/data_acquisition/download_public_datasets.py --output-dir data/external
python research/data_acquisition/audit_industrial_inventories.py
python research/data_acquisition/run_inventory_models.py
python research/uci_steel_public_validation/run_benchmark.py
```

The downloader stores raw files under `data/external/`, creates `DATA_MANIFEST.json` with provenance and SHA-256/MD5 hashes, and verifies Zenodo MD5 checksums. If the Zenodo metadata API is blocked or rate-limited (as can happen on hosted CI runners), it falls back to the record's direct file URLs. Do not commit raw binaries to Git; GitHub Actions stores them as run artifacts.

## Analysis outputs

- `reports/public_validation/uci_steel_advanced/`: model metrics, test predictions, bootstrap interval, carbon scenario and figures.
- `reports/public_validation/inventory_audit/`: 47-sheet/table audit, PTA/PX distributions, refinery K-means assignments and cluster summaries.
- `docs/PUBLIC_DATA_VALIDATION_RESULTS_2026-12-27.md`: latest executed results and limitations.

## Model boundaries

UCI validates generic load forecasting only. Petrochemical and refinery inventories are static/cross-sectional; the K-means clusters are descriptive, not causal. PTA/PX carbon-intensity values are reference distributions, not approved site-specific emission factors. None of these public datasets demonstrates savings or establishes TRL 5 for an olefin/PTA plant. That requires an integrated relevant-environment test with representative historian/OPC-UA data and witnessed operator acceptance.
