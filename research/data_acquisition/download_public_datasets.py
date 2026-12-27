#!/usr/bin/env python3
"""Download curated industrial datasets with provenance and checksum verification."""
from __future__ import annotations
import argparse, hashlib, json, os
from pathlib import Path
from urllib.parse import quote
import requests

ZENODO_RECORDS = {
    "china_petrochemical_inventory": {
        "id": "18644356",
        "title": "Facility-Level, process-based CO2 emissions inventory of China's petrochemical plants",
        "doi": "10.5281/zenodo.18644356",
        "license": "Apache-2.0",
        "selected": {
            "Supplementary Data S1.xlsx": "81635732bb3de3e4573a4f38b032e45d",
            "China Petrochemical plant data_CI & CO2 emission.xlsx": "b2fb21f62d943ce4486ec3d68c19a849",
            "Process data_collected AD & EF_caculated CI.xlsx": "7c23e1abf44827ee7bc5b72f5fbbaf9e",
            "data_CI.csv": "73906b78b01d69298426708551f4a1c1",
            "data_EF.csv": "3bee62cb8114b64cca851ddadb0031f2",
            "data_Q.csv": "97abf132c0377adb3753b24cca418114",
            "Emission_CO2prpMC_2021.csv": "d6b5349dc7427b0d10411c24f9baaed1",
        },
    },
    "global_refinery_decarbonization": {
        "id": "14059681",
        "title": "The dataset of the plant-level decarbonization pathways and mitigation cost of global oil refineries",
        "doi": "10.5281/zenodo.14059681",
        "license": "CC-BY-4.0",
        "selected": {
            "The plant-level, process unit-based carbon emission data for global refineries.xlsx": "d6c0fc70b2d74acde4c1faaff714364b",
            "Figure 4.xlsx": "1b109d7d327de4b6dee347fbfbd4675b",
            "Real-world examples.xlsx": "2cbca4d28afe9387d3e5557bbb6d5548",
        },
    },
}
UCI_URL = "https://archive.ics.uci.edu/static/public/851/steel+industry+energy+consumption.zip"
HEADERS = {"User-Agent": "Khalij-iEMS-public-data-validator/1.0", "Accept": "application/json"}

def hashes(path: Path) -> dict[str, str]:
    sha, md5 = hashlib.sha256(), hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            sha.update(chunk); md5.update(chunk)
    return {"sha256": sha.hexdigest(), "md5": md5.hexdigest()}

def stream_download(url: str, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, headers=HEADERS, stream=True, timeout=(30, 240)) as r:
        r.raise_for_status()
        with dest.open("wb") as f:
            for chunk in r.iter_content(1024 * 1024):
                if chunk: f.write(chunk)

def zenodo_file_map(record_id: str):
    """Metadata API is best effort; direct record-file URLs are the fallback."""
    if os.getenv("KHALIJ_SKIP_ZENODO_API") == "1":
        return {}, {}, "forced direct-download fallback test"
    try:
        r = requests.get(f"https://zenodo.org/api/records/{record_id}", headers=HEADERS, timeout=60)
        r.raise_for_status()
        if "json" not in r.headers.get("content-type", "").lower():
            raise ValueError(f"Zenodo metadata endpoint returned {r.headers.get('content-type')}")
        record = r.json()
        return record, {f["key"]: f for f in record.get("files", [])}, None
    except Exception as exc:  # noqa: BLE001 - public API may be rate-limited/blocked in CI
        return {}, {}, f"{type(exc).__name__}: {exc}"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-dir", default="data/external")
    args = ap.parse_args()
    root = Path(args.output_dir); root.mkdir(parents=True, exist_ok=True)
    manifest = {"datasets": []}

    uci_dir = root / "uci_steel_851"
    uci_zip = uci_dir / "steel_industry_energy_consumption.zip"
    stream_download(UCI_URL, uci_zip)
    import zipfile
    with zipfile.ZipFile(uci_zip) as z:
        z.extractall(uci_dir)
    manifest["datasets"].append({
        "name": "UCI Steel Industry Energy Consumption", "doi": "10.24432/C52G8C",
        "source": UCI_URL, "license": "CC-BY-4.0",
        "files": [{"path": str(p), **hashes(p), "bytes": p.stat().st_size}
                  for p in uci_dir.rglob("*") if p.is_file()],
    })

    for slug, meta in ZENODO_RECORDS.items():
        record, file_map, api_error = zenodo_file_map(meta["id"])
        files = []
        for filename, expected_md5 in meta["selected"].items():
            item = file_map.get(filename)
            if item:
                url = item.get("links", {}).get("self")
                zenodo_checksum = item.get("checksum")
            else:
                url = f"https://zenodo.org/records/{meta['id']}/files/{quote(filename, safe='')}?download=1"
                zenodo_checksum = f"md5:{expected_md5}"
            if not url:
                raise RuntimeError(f"No download URL resolved for Zenodo {meta['id']} file {filename}")
            dest = root / slug / filename
            stream_download(url, dest)
            actual = hashes(dest)
            if actual["md5"].lower() != expected_md5.lower():
                raise ValueError(f"MD5 mismatch for {filename}: expected {expected_md5}, got {actual['md5']}")
            files.append({
                "name": filename, "path": str(dest), "bytes": dest.stat().st_size,
                **actual, "zenodo_checksum": zenodo_checksum, "download_url": url,
            })
        manifest["datasets"].append({
            "name": slug, "record_id": meta["id"], "doi": meta["doi"],
            "title": record.get("metadata", {}).get("title", meta["title"]),
            "record_url": f"https://zenodo.org/records/{meta['id']}",
            "license": meta["license"], "metadata_api_fallback_used": bool(api_error),
            "metadata_api_error": api_error, "files": files, "selected_files_not_found": [],
        })

    manifest_path = root / "DATA_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "manifest": str(manifest_path),
        "downloaded_files": sum(len(d["files"]) for d in manifest["datasets"]),
        "missing_files": {d["name"]: d.get("selected_files_not_found", []) for d in manifest["datasets"]},
        "metadata_api_fallbacks": [d["name"] for d in manifest["datasets"] if d.get("metadata_api_fallback_used")],
    }, indent=2))

if __name__ == "__main__":
    main()
