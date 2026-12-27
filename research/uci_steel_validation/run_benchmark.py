#!/usr/bin/env python3
"""Leakage-aware public benchmark for UCI Steel Industry Energy Consumption."""
from __future__ import annotations
import argparse, hashlib, json, platform
from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

DATASET_ID, EXPECTED_ROWS, TARGET = 851, 35_040, "Usage_kWh"
FORBIDDEN = {"CO2(tCO2)", "Load_Type"}
HORIZONS = {"15min": 1, "1h": 4, "24h": 96}

def smape(y: np.ndarray, p: np.ndarray) -> float:
    d = np.abs(y) + np.abs(p)
    v = np.divide(2 * np.abs(p-y), d, out=np.zeros_like(d, dtype=float), where=d != 0)
    return float(v.mean() * 100)

def load_data(data_path: str | None = None):
    source = Path(data_path) if data_path else Path("data/external/uci_steel_851/Steel_industry_data.csv")
    if not source.exists():
        raise FileNotFoundError(f"Downloaded UCI CSV not found: {source}. Run the data acquisition script first.")
    f = pd.read_csv(source)
    if "date" not in f.columns or TARGET not in f.columns:
        raise ValueError(f"Dataset schema mismatch: {list(f.columns)}")
    f["timestamp"] = pd.to_datetime(f["date"], dayfirst=True, errors="coerce")
    f[TARGET] = pd.to_numeric(f[TARGET], errors="coerce")
    f = f.dropna(subset=["timestamp", TARGET]).sort_values("timestamp")
    f = f.drop_duplicates("timestamp").reset_index(drop=True)
    if len(f) != EXPECTED_ROWS:
        raise ValueError(f"Expected {EXPECTED_ROWS} clean rows; got {len(f)}")
    if not (f.timestamp.diff().dropna() == pd.Timedelta(minutes=15)).all():
        raise ValueError("Expected strictly 15-minute observations")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    return f, digest

def make_frame(raw: pd.DataFrame, h: int) -> pd.DataFrame:
    x = pd.DataFrame(index=raw.index)
    x["usage_t"] = raw[TARGET]
    for c in ("Lagging_Current_Reactive.Power_kVarh", "Leading_Current_Reactive_Power_kVarh",
              "Lagging_Current_Power_Factor", "Leading_Current_Power_Factor"):
        if c in raw.columns:
            x[c] = pd.to_numeric(raw[c], errors="coerce")
    tt = raw.timestamp + pd.to_timedelta(h * 15, unit="min")
    x["target_hour"], x["target_dayofweek"] = tt.dt.hour, tt.dt.dayofweek
    x["target_is_weekend"], x["target_month"] = (tt.dt.dayofweek >= 5).astype(int), tt.dt.month
    x["target_timestamp"] = tt
    x["y"] = raw[TARGET].shift(-h)
    x["baseline_persistence"] = raw[TARGET]
    x["baseline_daily"] = raw[TARGET].shift(96-h)
    x["baseline_weekly"] = raw[TARGET].shift(672-h)
    return x.dropna(subset=["y"]).reset_index(drop=True)

def score(y, p, train_y):
    mae = float(mean_absolute_error(y,p))
    scale = float(np.mean(np.abs(np.diff(train_y)))) if len(train_y)>1 else float("nan")
    return {"mae_kwh":mae, "rmse_kwh":float(np.sqrt(mean_squared_error(y,p))),
            "smape_pct":smape(y,p), "r2":float(r2_score(y,p)),
            "mase":mae/scale if np.isfinite(scale) and scale>0 else None}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-path", default=None)
    ap.add_argument("--output-dir", default="reports/public_validation/uci_steel")
    out = Path(ap.parse_args().output_dir); out.mkdir(parents=True, exist_ok=True)
    raw, digest = load_data(ap.parse_args().data_path)
    rows: list[dict[str,Any]] = []; split_meta = {}
    for hname, h in HORIZONS.items():
        d = make_frame(raw,h)
        times = np.sort(d.target_timestamp.unique())
        cut1, cut2 = times[int(len(times)*.70)], times[int(len(times)*.85)]
        tr = d[d.target_timestamp < cut1]
        va = d[(d.target_timestamp >= cut1)&(d.target_timestamp < cut2)]
        te = d[d.target_timestamp >= cut2]
        if min(len(tr),len(va),len(te)) == 0: raise ValueError(f"Empty split: {hname}")
        cols = [c for c in d.columns if c not in {"y","target_timestamp","baseline_persistence","baseline_daily","baseline_weekly"} and c not in FORBIDDEN]
        Xtr, Xva, Xte = tr[cols].astype(float), va[cols].astype(float), te[cols].astype(float)
        ytr, yva, yte = tr.y.to_numpy(), va.y.to_numpy(), te.y.to_numpy()
        candidates = {
            "ridge": make_pipeline(StandardScaler(), Ridge(alpha=10.0)),
            "hist_gradient_boosting": HistGradientBoostingRegressor(max_iter=250,learning_rate=.06,max_leaf_nodes=15,l2_regularization=1.0,random_state=42)
        }
        best, best_mae = None, float("inf")
        for name, model in candidates.items():
            model.fit(Xtr,ytr); m = float(mean_absolute_error(yva,model.predict(Xva)))
            if m < best_mae: best,best_mae=name,m
        model = candidates[best]
        Xtv = pd.concat([Xtr,Xva],ignore_index=True); ytv=np.concatenate([ytr,yva])
        model.fit(Xtv,ytv)
        rows.append({"horizon":hname,"model":best,"split":"test","n":len(te),**score(yte,model.predict(Xte),ytv)})
        for name,col in {"persistence":"baseline_persistence","daily_seasonal":"baseline_daily","weekly_seasonal":"baseline_weekly"}.items():
            mask=te[col].notna()
            if mask.any():
                rows.append({"horizon":hname,"model":name,"split":"test","n":int(mask.sum()),**score(te.loc[mask,"y"].to_numpy(),te.loc[mask,col].to_numpy(),ytv)})
        split_meta[hname]={"forecast_steps":h,"train_rows":len(tr),"validation_rows":len(va),"test_rows":len(te),
            "train_target_end":str(tr.target_timestamp.max()),"validation_target_start":str(va.target_timestamp.min()),
            "validation_target_end":str(va.target_timestamp.max()),"test_target_start":str(te.target_timestamp.min()),
            "test_target_end":str(te.target_timestamp.max()),"selected_model":best,"validation_mae_kwh":best_mae,"features":cols}
    result = pd.DataFrame(rows)
    result.to_csv(out/"test_metrics.csv",index=False)
    meta={"dataset_id":DATASET_ID,"dataset_name":"UCI Steel Industry Energy Consumption","doi":"10.24432/C52G8C",
      "license":"CC BY 4.0","expected_source_rows":EXPECTED_ROWS,"validated_rows":len(raw),
      "source_file_sha256":digest,"python":platform.python_version(),"pandas":pd.__version__,
      "numpy":np.__version__,"scikit_learn":sklearn.__version__,"excluded_columns":sorted(FORBIDDEN),
      "split":"chronological by target timestamp 70/15/15","selection":"validation MAE; refit train+validation; one test evaluation",
      "splits":split_meta,"limitations":["External steel-site data, not olefin/PTA data.",
      "CO2(tCO2) excluded: UCI lists unit ppm; no physical emissions calculation.",
      "No causal savings, site-specific Scope 2 factor, or plant deployment claim."]}
    (out/"run_metadata.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
    print(result.to_string(index=False)); print(f"Artifacts: {out.resolve()}")

if __name__ == "__main__": main()
