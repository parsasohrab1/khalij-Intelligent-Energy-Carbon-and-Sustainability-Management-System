"""Reproducible hour-ahead electrical-load forecasting on UCI 851.

Research evidence only. No carbon savings, intervention or TRL-5 claims.
Run: python research/portfolio_steel_energy/run.py research-data/portfolio-steelmind/official/Steel_industry_data.csv
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SHA = "9b1cee6f9cb9cd9df2b95814ca90a9a2ff15b7f5f1fba0fae3c643e82072eacc"
FEATURES = ["lag1", "lag2", "lag3", "lag24", "lag48", "lag168", "rolling6", "rolling24", "hour_sin", "hour_cos", "dow_sin", "dow_cos", "weekend"]
MODELS = ("ridge", "hist_gradient_boosting", "extra_trees")


def frame(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA:
        raise ValueError("Official UCI CSV hash mismatch; review data version before proceeding")
    raw = pd.read_csv(path)
    if len(raw) != 35040:
        raise ValueError("unexpected source row count")
    t = pd.to_datetime(raw.date, format="%d/%m/%Y %H:%M")
    if t.nunique() != len(t) or raw.Usage_kWh.isna().any() or (raw.Usage_kWh < 0).any():
        raise ValueError("unexpected duplicate, missing or negative usage")
    s = pd.Series(raw.Usage_kWh.to_numpy(), index=t).sort_index()
    if not (s.index.to_series().diff().iloc[1:] == pd.Timedelta(minutes=15)).all():
        raise ValueError("irregular timestamp spacing")
    # Timestamp alignment declared as interval end. Exclude incomplete boundary hours.
    h = s.resample("h", closed="right", label="right").sum(min_count=4)
    f = pd.DataFrame({"y": h})
    for k in (1, 2, 3, 24, 48, 168):
        f[f"lag{k}"] = h.shift(k)
    f["rolling6"] = h.shift(1).rolling(6).mean()
    f["rolling24"] = h.shift(1).rolling(24).mean()
    f["hour_sin"] = np.sin(2*np.pi*f.index.hour/24)
    f["hour_cos"] = np.cos(2*np.pi*f.index.hour/24)
    f["dow_sin"] = np.sin(2*np.pi*f.index.dayofweek/7)
    f["dow_cos"] = np.cos(2*np.pi*f.index.dayofweek/7)
    f["weekend"] = (f.index.dayofweek >= 5).astype(int)
    return f.dropna()


def models():
    return {
        "ridge": make_pipeline(StandardScaler(), Ridge(alpha=10)),
        "hist_gradient_boosting": HistGradientBoostingRegressor(max_iter=180, max_leaf_nodes=15, min_samples_leaf=20, random_state=42),
        "extra_trees": ExtraTreesRegressor(n_estimators=150, min_samples_leaf=5, random_state=42, n_jobs=2),
    }


def score(y, p):
    y, p = np.asarray(y), np.asarray(p)
    e = p-y
    return {"mae_kwh": float(np.mean(abs(e))), "rmse_kwh": float(np.sqrt(np.mean(e**2))),
            "bias_kwh": float(np.mean(e)), "wape_percent": float(100*np.sum(abs(e))/np.sum(abs(y)))}


def block_ci(y, selected, comparator, block=168, repeats=1000):
    """Circular 7-day block bootstrap of paired MAE difference, descriptive only."""
    err = np.abs(np.asarray(selected)-y) - np.abs(np.asarray(comparator)-y)
    rng = np.random.default_rng(42)
    n = len(err)
    estimates = []
    for _ in range(repeats):
        starts = rng.integers(0, n, size=math.ceil(n/block))
        idx = ((starts[:, None]+np.arange(block)) % n).ravel()[:n]
        estimates.append(float(err[idx].mean()))
    return [float(x) for x in np.quantile(estimates,[.025,.975])]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("data", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    f = frame(args.data)
    tr, va, ca, te = f.loc[:"2018-08-31"], f.loc["2018-09-01":"2018-09-30"], f.loc["2018-10-01":"2018-10-31"], f.loc["2018-11-01":]
    if min(map(len,(tr,va,ca,te))) < 100:
        raise ValueError("insufficient chronological split")
    baselines = ("lag1","lag24","lag168")
    val = {name:score(va.y,va[name]) for name in baselines}
    for name,m in models().items():
        m.fit(tr[FEATURES],tr.y)
        val[name] = score(va.y,np.maximum(0,m.predict(va[FEATURES])))
    winner = min(val,key=lambda k:val[k]["mae_kwh"])
    out = args.out or args.data.parent.parent/"model_outputs"
    out.mkdir(parents=True,exist_ok=True)
    full = pd.concat([tr,va])
    fitted = models()
    for name,m in fitted.items():
        m.fit(full[FEATURES],full.y)
        joblib.dump({"model":m,"features":FEATURES,"target":"next-hour kWh","trained_through":"2018-09-30"},out/f"{name}.joblib")
    preds = {name:te[name].to_numpy() for name in baselines}
    preds.update({name:np.maximum(0,m.predict(te[FEATURES])) for name,m in fitted.items()})
    cal = np.maximum(0,fitted[winner].predict(ca[FEATURES])) if winner in fitted else ca[winner].to_numpy()
    residuals = np.sort(np.abs(cal-ca.y.to_numpy()))
    q = float(residuals[min(len(residuals),math.ceil((len(residuals)+1)*.95))-1])
    p = preds[winner]
    y = te.y.to_numpy()
    # Training/validation threshold solely for descriptive peak warning.
    threshold = float(full.y.quantile(.9))
    actual, alarm = y>=threshold,p>=threshold
    tp,fp,fn = int((actual&alarm).sum()),int((~actual&alarm).sum()),int((actual&~alarm).sum())
    report = {
        "source": "UCI Steel Industry Energy Consumption 851, DOI 10.24432/C52G8C, CC BY 4.0", "sha256":SHA,
        "raw_15min_rows":35040,"eligible_hourly_rows":len(f),
        "split":{"train":"Jan-Aug 2018","validation":"Sep 2018","calibration":"Oct 2018","test":"Nov-Dec 2018","counts":dict(zip(("train","validation","calibration","test"),map(len,(tr,va,ca,te))))},
        "features":FEATURES,"excluded":["CO2(tCO2)","Load_Type","contemporaneous reactive power, power factor and target usage"],
        "selected_model_on_validation":winner,"validation":val,"test":{name:score(y,pred) for name,pred in preds.items()},
        "selected_vs_weekly_paired_mae_ci_kwh":block_ci(y,p,preds["lag168"]),
        "calibrated_interval":{"nominal":.95,"empirical_coverage":float(np.mean(abs(y-p)<=q)),"half_width_kwh":q,"note":"Temporal dependence and drift; no guaranteed coverage"},
        "peak_warning":{"threshold_kwh":threshold,"tp":tp,"fp":fp,"fn":fn,"precision":tp/(tp+fp) if tp+fp else None,"recall":tp/(tp+fn) if tp+fn else None},
        "runtime":{"sklearn":sklearn.__version__,"numpy":np.__version__,"pandas":pd.__version__},
        "limits":"One historic facility/year only. Explicit timestamp sort corrects midnight ordering. No grid carbon intensity, actual control decisions, causal savings, or relevant-environment TRL-5 demonstration."
    }
    (out/"results.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps(report,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
