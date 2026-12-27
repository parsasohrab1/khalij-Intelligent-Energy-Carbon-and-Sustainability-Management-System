#!/usr/bin/env python3
"""Profile downloaded static petrochemical/refinery inventories without treating them as time series."""
from __future__ import annotations
import argparse, json
from pathlib import Path
import pandas as pd

def profile_frame(df: pd.DataFrame):
    return {
        "rows": int(df.shape[0]), "columns": int(df.shape[1]),
        "column_names": [str(c) for c in df.columns],
        "missing_by_column": {str(k): int(v) for k,v in df.isna().sum().items()},
        "numeric_summary": json.loads(df.describe(include="all").to_json()),
    }

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--data-dir",default="data/external")
    ap.add_argument("--output-dir",default="reports/public_validation/inventory_audit")
    args=ap.parse_args()
    root=Path(args.data_dir); out=Path(args.output_dir); out.mkdir(parents=True,exist_ok=True)
    results=[]
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name=="DATA_MANIFEST.json" or path.suffix.lower() not in {".xlsx",".csv"}:
            continue
        item={"file":str(path),"bytes":path.stat().st_size,"sheets":[]}
        try:
            if path.suffix.lower()==".xlsx":
                book=pd.ExcelFile(path)
                for sheet in book.sheet_names:
                    df=pd.read_excel(path,sheet_name=sheet)
                    item["sheets"].append({"sheet":sheet,**profile_frame(df)})
            else:
                df=pd.read_csv(path,low_memory=False)
                item["sheets"].append({"sheet":"CSV",**profile_frame(df)})
        except Exception as exc:
            item["error"]=f"{type(exc).__name__}: {exc}"
        results.append(item)
    payload={"profiled_files":len(results),"datasets":results,
      "interpretation_guardrail":"Static/cross-sectional inventory profiles only. No temporal forecasting or causal effect is inferred."}
    (out/"inventory_data_audit.json").write_text(json.dumps(payload,indent=2,ensure_ascii=False,default=str),encoding="utf-8")
    flat=[]
    for ds in results:
        for sh in ds.get("sheets",[]):
            flat.append({"file":ds["file"],"sheet":sh["sheet"],"rows":sh["rows"],"columns":sh["columns"],
                         "columns_list":" | ".join(sh["column_names"]),"missing_cells":sum(sh["missing_by_column"].values())})
    pd.DataFrame(flat).to_csv(out/"inventory_sheet_index.csv",index=False)
    print(json.dumps({"profiled_files":len(results),"sheets":len(flat),"audit":str(out/"inventory_data_audit.json"),
                      "index":str(out/"inventory_sheet_index.csv")},indent=2))
    for row in flat: print(f"{row['file']} :: {row['sheet']} :: {row['rows']} rows x {row['columns']} cols")
if __name__=="__main__": main()
