"""Chronological 60-minute electricity forecast, with no contemporaneous target proxies."""
from __future__ import annotations
import argparse, hashlib, json, math, zipfile
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

URL = "https://archive.ics.uci.edu/static/public/851/steel+industry+energy+consumption.zip"
ZIP_SHA = "d82d28b33780ff1582507fcf08ae764ff648af459d58234370c551e62aadeaef"
CSV_SHA = "9b1cee6f9cb9cd9df2b95814ca90a9a2ff15b7f5f1fba0fae3c643e82072eacc"
HORIZON = 4
ROOT = Path(__file__).resolve().parents[2]
def sha256(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def load_series(path: Path):
    path = Path(path)
    if sha256(path) != ZIP_SHA:
        raise ValueError("Unexpected archive checksum; investigate provenance before training")
    with zipfile.ZipFile(path) as z:
        raw = z.read("Steel_industry_data.csv")
    if hashlib.sha256(raw).hexdigest() != CSV_SHA:
        raise ValueError("Unexpected CSV checksum")
    import io
    d = pd.read_csv(io.BytesIO(raw))
    ts = pd.to_datetime(d["date"], format="%d/%m/%Y %H:%M", errors="raise")
    y = pd.to_numeric(d["Usage_kWh"], errors="raise")
    if len(d) != 35040 or not ts.is_unique:
        raise ValueError("Unexpected time axis")
    order = np.argsort(ts.to_numpy(), kind="stable")
    ts, y = ts.iloc[order], y.iloc[order]
    if not (ts.diff().dropna() == pd.Timedelta(minutes=15)).all():
        raise ValueError("Noncontiguous data; do not silently interpolate")
    if not np.isfinite(y).all() or (y < 0).any():
        raise ValueError("Invalid measured consumption")
    return pd.Series(y.to_numpy(), index=pd.DatetimeIndex(ts), name="usage_kwh")

def features(s: pd.Series):
    """At origin t the last measured 15-minute consumption is y[t]. No future inputs."""
    x = pd.DataFrame(index=s.index)
    for lag in (0, 1, 2, 3, 4, 8, 12, 24, 48, 96, 192, 672):
        x[f"lag_{lag}"] = s.shift(lag)
    for window in (4, 16, 96, 672):
        x[f"mean_{window}"] = s.rolling(window).mean()
        x[f"std_{window}"] = s.rolling(window).std()
    slot = (s.index.hour * 60 + s.index.minute) / 1440
    x["day_sin"], x["day_cos"] = np.sin(2*np.pi*slot), np.cos(2*np.pi*slot)
    for i in range(7):
        x[f"dow_{i}"] = (s.index.dayofweek == i).astype(int)
    # Schedules are calendar-derived; no Load_Type, reactive power, CO2 or future actuals.
    return x

def make_frame(s):
    x = features(s)
    target = sum(s.shift(-i) for i in range(1, HORIZON+1)).rename("target")
    baselines = pd.DataFrame({
        "persistence": HORIZON*s,
        "previous_day": sum(s.shift(96-i) for i in range(1,HORIZON+1)),
        "previous_week": sum(s.shift(672-i) for i in range(1,HORIZON+1)),
    })
    return pd.concat([x,target,baselines],axis=1).dropna(), list(x.columns)

def split_frame(frame):
    # Fixed disjoint calendar partitions; discard last 4 origins at partition boundaries
    # because their target would extend into the next phase.
    dates = ("2018-07-01", "2018-09-01", "2018-11-01")
    a,b,c = map(pd.Timestamp, dates)
    horizon = pd.Timedelta(minutes=15*HORIZON)
    end = frame.index + horizon
    return (frame[end < a], frame[(frame.index>=a)&(end<b)],
            frame[(frame.index>=b)&(end<c)], frame[frame.index>=c])

def metrics(y, pred):
    y,pred=np.asarray(y),np.asarray(pred); err=y-pred
    return dict(mae_kwh=float(np.mean(abs(err))), rmse_kwh=float(np.sqrt(np.mean(err**2))),
                wape_pct=float(np.sum(abs(err))/np.sum(abs(y))*100),
                bias_kwh=float(np.mean(pred-y)), n=len(y))

def candidates():
    yield "ridge_1", make_pipeline(StandardScaler(),Ridge(alpha=1.0))
    yield "ridge_100", make_pipeline(StandardScaler(),Ridge(alpha=100.0))
    for leaf in (15,31):
        yield f"hgb_{leaf}", HistGradientBoostingRegressor(max_iter=150,max_leaf_nodes=leaf,
                 learning_rate=.08,min_samples_leaf=40,l2_regularization=1.0,
                 early_stopping=False,random_state=42)

def finite_quantile(values, alpha=.1):
    values=np.asarray(values,dtype=float)
    if len(values)==0 or not np.isfinite(values).all(): raise ValueError("Invalid residual sample")
    rank=min(len(values), math.ceil((len(values)+1)*(1-alpha)))
    return float(np.sort(values)[rank-1])

def interval_metrics(y, pred, q):
    lower=np.maximum(0,pred-q); upper=pred+q
    return dict(coverage=float(np.mean((y>=lower)&(y<=upper))),mean_width_kwh=float(np.mean(upper-lower)))

def run(path, out):
    s=load_series(path); frame, cols=make_frame(s); train,val,cal,test=split_frame(frame)
    if min(map(len,(train,val,cal,test)))<100: raise ValueError("Insufficient partitions")
    winners=[]; val_results={}
    for name,mdl in candidates():
        mdl.fit(train[cols],train.target)
        pred=np.maximum(0,mdl.predict(val[cols]))
        val_results[name]=metrics(val.target,pred)
        winners.append((val_results[name]["mae_kwh"], name,mdl))
    _,name,mdl=min(winners,key=lambda row:(row[0],row[1]))
    combined=pd.concat([train,val]); mdl.fit(combined[cols],combined.target)
    pred_cal=np.maximum(0,mdl.predict(cal[cols])); pred=np.maximum(0,mdl.predict(test[cols]))
    q=finite_quantile(abs(cal.target-pred_cal))
    daily=abs(cal.target-pred_cal).groupby(cal.index.normalize()).max()
    daily_q=finite_quantile(daily)
    report=dict(data=dict(archive_sha256=sha256(path),csv_sha256=CSV_SHA,source=URL,
        rows=len(s),start=str(s.index[0]),end=str(s.index[-1]),interval_minutes=15,ordering="sorted by reported timestamps; original CSV places midnight at end of each date block"),
        protocol=dict(horizon_minutes=60,target="sum of next 4 measured Usage_kWh values",
        features=cols, partitions={k:dict(n=len(v),start=str(v.index[0]),end=str(v.index[-1]))
        for k,v in zip(("train","selection","calibration","test"),(train,val,cal,test))},
        selection_metric="validation MAE, then refit same hyperparameters on train+selection",
        library_versions={"sklearn":sklearn.__version__,"numpy":np.__version__,"pandas":pd.__version__}),
        selection=val_results,selected_model=name, test={name:metrics(test.target,pred)},
        intervals={"pointwise_empirical_90":dict(q=q,**interval_metrics(test.target.to_numpy(),pred,q)),
                   "daily_max_residual_90":dict(q=daily_q,calibration_days=len(daily),
                   **interval_metrics(test.target.to_numpy(),pred,daily_q))},
        subgroups={})
    for base in ("persistence","previous_day","previous_week"):
        report["test"][base]=metrics(test.target,test[base])
    for key,mask in {"weekday":test.index.dayofweek<5,"weekend":test.index.dayofweek>=5}.items():
        report["subgroups"][key]={**metrics(test.target[mask],pred[mask]),
                                  **interval_metrics(test.target.to_numpy()[mask],pred[mask],q)}
    # Paired circular moving-block bootstrap on daily mean absolute-error differences.
    # This measures sensitivity to blocks of days; it is not an independent-plant CI.
    dif=(abs(test.target-test.persistence)-abs(test.target-pred)).groupby(test.index.normalize()).mean().to_numpy()
    rng=np.random.default_rng(42); n=len(dif); block=7
    draws=[]
    for _ in range(2000):
        starts=rng.integers(0,n,size=math.ceil(n/block))
        idx=(starts[:,None]+np.arange(block))%n
        draws.append(float(dif[idx.ravel()[:n]].mean()))
    report["paired_7day_bootstrap_persistence_improvement_kwh"]={
        "mean":float(dif.mean()),"p2_5":float(np.quantile(draws,.025)),
        "p97_5":float(np.quantile(draws,.975)),"days":n,"resamples":2000}
    lower=np.maximum(0,pred-daily_q); upper=pred+daily_q
    covered=pd.Series((test.target.to_numpy()>=lower)&(test.target.to_numpy()<=upper),index=test.index)
    report["intervals"]["daily_max_residual_90"]["all_origins_covered_days_fraction"]=float(covered.groupby(covered.index.normalize()).all().mean())
    # Retrospective replay only; no causal claims, no assumed carbon factor.
    report["limitations"]=["Single steel site; not validation at olefin/PTA facility.",
         "Midnight placement in source CSV is ambiguous; uses reported timestamps sorted ascending, not assumed next-day shift.",
         "No independent plant, real-time OPC-UA integration or operator-approved pilot.",
         "Intervals are retrospective empirical results with serial dependence, not distribution-free guarantees.",
         "No measured emissions savings, no direct Scope 1/3 calculation or autonomous control.",
         "Research only; do not deploy without independent validation."]
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    joblib.dump({"model":mdl,"features":cols,"q":q,"daily_q":daily_q,
                 "horizon":HORIZON,"training_end":str(combined.index[-1])},out/"steel_forecast.joblib",compress=3)
    report["artifact_sha256"]=sha256(out/"steel_forecast.joblib")
    pd.DataFrame({"timestamp":test.index,"actual_next_60m_kwh":test.target.to_numpy(),
                  "predicted_next_60m_kwh":pred,"lower":np.maximum(0,pred-q),"upper":pred+q,
                  **{n:test[n].to_numpy() for n in ("persistence","previous_day","previous_week")}}).to_csv(out/"test_predictions.csv",index=False)
    (out/"steel_metrics.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    return report

def replay_forecast(series, artifact, *, carbon_factor_kg_per_kwh=None):
    """Research forecast only. Load only a trusted, locally generated joblib artifact."""
    if len(series)<673 or not isinstance(series.index,pd.DatetimeIndex):
        raise ValueError("Need at least 673 chronological readings")
    if not series.index.is_unique or not series.index.is_monotonic_increasing or not (series.index.to_series().diff().dropna()==pd.Timedelta(minutes=15)).all():
        raise ValueError("Need contiguous unique 15-minute history")
    if not np.isfinite(series).all() or (series<0).any(): raise ValueError("Invalid energy history")
    x=features(series).iloc[[-1]]
    # max lag is 672, so at least 673 observations are necessary.
    if x[artifact["features"]].isna().any().any(): raise ValueError("Insufficient history for model")
    p=max(0.,float(artifact["model"].predict(x[artifact["features"]])[0]))
    result={"prediction_kwh":p,"lower_kwh":max(0.,p-artifact["q"]),"upper_kwh":p+artifact["q"],
            "horizon_minutes":60,"scope":"retrospective_research_only"}
    if carbon_factor_kg_per_kwh is not None:
        f=float(carbon_factor_kg_per_kwh)
        if not math.isfinite(f) or f<0: raise ValueError("Invalid carbon factor")
        result["scenario_scope2_kgco2e"]=p*f
        result["carbon_factor_kg_per_kwh"]=f
        result["carbon_note"]="User-supplied scenario factor, not measured emissions or savings."
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--data",type=Path,default=ROOT/"data/raw/steel.zip")
    p.add_argument("--out",type=Path,default=ROOT/"data/models/steel_benchmark");a=p.parse_args()
    res=run(a.data,a.out);print(json.dumps(res["test"],indent=2))
