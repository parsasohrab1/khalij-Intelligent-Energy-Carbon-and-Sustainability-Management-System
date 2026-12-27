#!/usr/bin/env python3
"""Download curated, openly licensed real industrial datasets with provenance."""
from __future__ import annotations
import argparse, hashlib, json, re
from pathlib import Path
import requests

ZENODO_RECORDS = {
    "china_petrochemical_inventory": {
        "id": "18644356",
        "selected": [
            "Supplementary Data S1.xlsx",
            "China Petrochemical plant data_CI & CO2 emission.xlsx",
            "Process data_collected AD & EF_caculated CI.xlsx",
            "data_CI.csv",
            "data_EF.csv",
            "data_Q.csv",
            "Emission_CO2prpMC_2021.csv",
        ],
        "doi": "10.5281/zenodo.18644356",
        "license": "Apache-2.0",
    },
    "global_refinery_decarbonization": {
        "id": "14059681",
        "selected": [
            "The plant-level, process unit-based carbon emission data for global refineries.xlsx",
            "Figure 4.xlsx",
            "Real-world examples.xlsx",
        ],
        "doi": "10.5281/zenodo.14059681",
        "license": "CC-BY-4.0",
    },
}
UCI_URL = "https://archive.ics.uci.edu/static/public/851/steel+industry+energy+consumption.zip"

def sha256(path: Path) -> str:
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
    return h.hexdigest()

def stream_download(url: str, dest: Path):
    dest.parent.mkdir(parents=True,exist_ok=True)
    with requests.get(url,stream=True,timeout=(30,180)) as r:
        r.raise_for_status()
        with dest.open("wb") as f:
            for chunk in r.iter_content(1024*1024):
                if chunk: f.write(chunk)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--output-dir",default="data/external")
    args=ap.parse_args()
    root=Path(args.output_dir); root.mkdir(parents=True,exist_ok=True)
    manifest={"datasets":[]}
    # UCI official static archive
    uci_dir=root/"uci_steel_851"
    uci_zip=uci_dir/"steel_industry_energy_consumption.zip"
    stream_download(UCI_URL,uci_zip)
    import zipfile
    with zipfile.ZipFile(uci_zip) as z: z.extractall(uci_dir)
    manifest["datasets"].append({
        "name":"UCI Steel Industry Energy Consumption","doi":"10.24432/C52G8C",
        "source":UCI_URL,"license":"CC-BY-4.0",
        "files":[{"path":str(p),"sha256":sha256(p),"bytes":p.stat().st_size}
                 for p in uci_dir.rglob("*") if p.is_file()]
    })
    # Zenodo selected source files only, not the complete multi-GB version history.
    for slug,meta in ZENODO_RECORDS.items():
        api=f"https://zenodo.org/api/records/{meta['id']}"
        record=requests.get(api,timeout=60).json()
        files=[]
        for item in record.get("files",[]):
            if item.get("key") in meta["selected"]:
                dest=root/slug/item["key"]
                stream_download(item["links"]["self"],dest)
                files.append({"path":str(dest),"name":item["key"],"bytes":dest.stat().st_size,
                              "sha256":sha256(dest),"zenodo_checksum":item.get("checksum")})
        missing=sorted(set(meta["selected"])-{x["name"] for x in files})
        manifest["datasets"].append({"name":slug,"record_id":meta["id"],"doi":meta["doi"],
            "record_url":f"https://zenodo.org/records/{meta['id']}","license":meta["license"],
            "record_metadata":{k:record.get(k) for k in ("title","publication_date","version","metadata")},
            "files":files,"selected_files_not_found":missing})
    (root/"DATA_MANIFEST.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps({"manifest":str(root/"DATA_MANIFEST.json"),
      "downloaded_files":sum(len(d["files"]) for d in manifest["datasets"]),
      "missing_files":{d["name"]:d.get("selected_files_not_found",[]) for d in manifest["datasets"]}},indent=2))

if __name__=="__main__": main()
