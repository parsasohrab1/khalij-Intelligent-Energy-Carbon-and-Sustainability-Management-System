#!/usr/bin/env python3
"""Static refinery clustering and PTA/PX carbon-intensity benchmark."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

OUT=Path("reports/public_validation/inventory_audit")
OUT.mkdir(parents=True,exist_ok=True)

def refinery_clusters():
    p=Path("data/external/global_refinery_decarbonization/The plant-level, process unit-based carbon emission data for global refineries.xlsx")
    d=pd.read_excel(p)
    features=[
      "CO2 emissions from furnace and boilers (kg/bbl)",
      "CO2 emissions from SMR (kg/bbl)",
      "CO2 emissions from FCC (kg/bbl)",
      "H2 produced by SMR (kg/bbl)",
      "Coke produced by FCC (kg/bbl)",
      "CO2 emissions from refinery fuel gas (RFG) (kg/bbl)",
    ]
    x=d[features].apply(pd.to_numeric,errors="coerce")
    valid=x.notna().all(axis=1)
    x=x.loc[valid]
    z=StandardScaler().fit_transform(x)
    scores=[]
    for k in range(2,7):
        model=KMeans(n_clusters=k,n_init=20,random_state=42)
        labels=model.fit_predict(z)
        scores.append({"k":k,"silhouette":float(silhouette_score(z,labels)),"inertia":float(model.inertia_)})
    best=max(scores,key=lambda a:a["silhouette"])
    model=KMeans(n_clusters=best["k"],n_init=20,random_state=42).fit(z)
    assigned=d.loc[valid,["Refinery number","Region","Configuration Type"]].copy()
    assigned["cluster"]=model.labels_+1
    assigned.to_csv(OUT/"refinery_carbon_profile_clusters.csv",index=False)
    summary=assigned.groupby("cluster").size().rename("refineries").to_frame()
    summary=summary.join(d.loc[valid].assign(cluster=model.labels_+1).groupby("cluster")[features].median())
    summary.to_csv(OUT/"refinery_cluster_medians.csv")
    pd.DataFrame(scores).to_csv(OUT/"refinery_cluster_selection.csv",index=False)
    return {"rows_clustered":int(len(x)),"features":features,"selected_k":best["k"],
            "selected_silhouette":best["silhouette"],"candidate_scores":scores}

def petrochemical_pta_px():
    p=Path("data/external/china_petrochemical_inventory/China Petrochemical plant data_CI & CO2 emission.xlsx")
    d=pd.read_excel(p)
    products=["PTA","PX"]
    fields=["Carbon Intensity (t CO2/t)","Fuel combustion (t CO2/t)",
            "Electricity consumption (t CO2/t)","Steam consumption (t CO2/t)",
            "Process emission (t CO2/t)","Total emission (Mt CO2)","Capacity (mtpa)"]
    d=d[d["Product abbreviation"].astype(str).str.upper().isin(products)].copy()
    for c in fields: d[c]=pd.to_numeric(d[c],errors="coerce")
    rows=[]
    for product,g in d.groupby(d["Product abbreviation"].astype(str).str.upper()):
        for c in fields:
            s=g[c].dropna()
            rows.append({"product":product,"metric":c,"n":int(s.size),
                         "mean":float(s.mean()) if len(s) else None,
                         "median":float(s.median()) if len(s) else None,
                         "p25":float(s.quantile(.25)) if len(s) else None,
                         "p75":float(s.quantile(.75)) if len(s) else None})
    pd.DataFrame(rows).to_csv(OUT/"pta_px_carbon_intensity_benchmark.csv",index=False)
    d[["Product abbreviation","Product","Category","Tier","Technology","Process","Region"]+fields].to_csv(
        OUT/"pta_px_source_rows.csv",index=False)
    return {"pta_px_records":int(len(d)),
            "product_counts":{str(k):int(v) for k,v in d["Product abbreviation"].astype(str).str.upper().value_counts().items()},
            "summary_metrics":fields}

def main():
    ref=refinery_clusters()
    petro=petrochemical_pta_px()
    payload={"refinery_unsupervised_clustering":ref,"petrochemical_pta_px_benchmark":petro,
      "guardrails":["Static inventory only; no operational time-series inference.",
        "K-means clusters are descriptive profiles, not causal classes or plant recommendations.",
        "PTA/PX inventory values are cross-sectional benchmarks; do not treat as site-specific factors or guaranteed targets."]}
    (OUT/"inventory_model_results.json").write_text(json.dumps(payload,indent=2),encoding="utf-8")
    print(json.dumps(payload,indent=2))
if __name__=="__main__": main()
