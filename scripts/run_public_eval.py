#!/usr/bin/env python3
"""Public maturity-level-5 evaluation for iEMS CCUS / Applied Energy resubmission pack.

Downloads UCI Gas Turbine CO and NOx (1-minute) data, runs temporal holdout forecasting
of turbine energy yield and IPCC-style CO2 proxy from CO readings, with VSG+ELM vs baselines.
"""

from __future__ import annotations

import json
import math
import zipfile
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.linear_model import Ridge  # noqa: E402
from sklearn.metrics import mean_absolute_percentage_error  # noqa: E402

from app.ml.elm import train_elm  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "articles" / "ccus-public-eval"
FIG_DIR = OUT_DIR / "figures"
DATA_URL = (
    "https://archive.ics.uci.edu/static/public/551/gas+turbine+co+and+nox+emission+data+set.zip"
)
HORIZON = 12  # twelve sequential snapshots (public CSVs carry no timestamps)
HOLDOUT_FRAC = 0.2
BOOTSTRAP = 200
SEED = 42
FEATURES = [
    "AT",
    "AP",
    "AH",
    "AFDP",
    "GTEP",
    "TIT",
    "TAT",
    "CDP",
    "CO",
    "NOX",
]
TARGET_ENERGY = "TEY"
# IPCC-style illustrative factor: kg CO2 per kg CO (not plant stack certified)
CO_TO_CO2_KG_PER_KG = 3.67


def download_frame() -> pd.DataFrame:
    print("Downloading UCI gas turbine zip…", flush=True)
    with urlopen(DATA_URL, timeout=120) as resp:
        payload = resp.read()
    with zipfile.ZipFile(BytesIO(payload)) as zf:
        names = sorted(n for n in zf.namelist() if n.lower().endswith(".csv"))
        # Use three operating years to keep runtime and memory modest.
        pick = names[-3:]
        parts = []
        for name in pick:
            with zf.open(name) as fh:
                parts.append(pd.read_csv(fh))
        frame = pd.concat(parts, ignore_index=True)
    frame.columns = [c.strip().upper() for c in frame.columns]
    if "NOX" not in frame.columns and "NOX.EMISSION" in frame.columns:
        frame = frame.rename(columns={"NOX.EMISSION": "NOX"})
    return frame


def build_supervised(
    frame: pd.DataFrame,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, pd.DataFrame]:
    """Rows t predict energy yield at t+HORIZON and CO2 proxy at same horizon."""
    if "ID" in frame.columns:
        work = frame.sort_values("ID", kind="mergesort").reset_index(drop=True)
    else:
        work = frame.copy()
    work = work.dropna(subset=FEATURES + [TARGET_ENERGY]).reset_index(drop=True)
    work["co2_proxy_kg"] = work["CO"].astype(float).clip(lower=0) * CO_TO_CO2_KG_PER_KG
    target_cols = [TARGET_ENERGY, "co2_proxy_kg"]
    n = len(work)
    feats = work[FEATURES].to_numpy(dtype=float)
    targets = work[target_cols].to_numpy(dtype=float)
    end = n - HORIZON
    X = feats[:end]
    y = targets[HORIZON : HORIZON + end]
    meta = work.iloc[:end].reset_index(drop=True)
    return X, y, np.arange(end), meta


def temporal_split(n: int, holdout: float) -> tuple[np.ndarray, np.ndarray]:
    cut = int(math.floor(n * (1.0 - holdout)))
    train = np.arange(0, cut)
    test = np.arange(cut, n)
    return train, test


def augment_mc(
    X_train: np.ndarray, y_train: np.ndarray, n_extra: int, seed: int
) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    if n_extra <= 0:
        return X_train, y_train
    n_extra = min(n_extra, 4000, len(X_train) * 2)
    idx = rng.choice(len(X_train), size=n_extra, replace=True)
    scale = np.std(X_train, axis=0, keepdims=True)
    noise = rng.normal(0, 0.02, size=(n_extra, X_train.shape[1])) * scale
    X_aug = X_train[idx] + noise
    y_aug = y_train[idx] + rng.normal(0, 0.01, size=(n_extra, y_train.shape[1])) * np.std(
        y_train, axis=0
    )
    return np.vstack([X_train, X_aug]), np.vstack([y_train, y_aug])


def mape_cols(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    out = {}
    names = ["energy_yield_mw", "co2_proxy_kg"]
    for j, name in enumerate(names):
        yt = y_true[:, j]
        yp = y_pred[:, j]
        mask = yt > 1e-6
        out[name] = float(mean_absolute_percentage_error(yt[mask], yp[mask]) * 100.0)
    out["mean_mape_pct"] = float(np.mean([out["energy_yield_mw"], out["co2_proxy_kg"]]))
    return out


def predict_elm_vsg(X_train, y_train, X_test, seed: int) -> np.ndarray:
    X_aug, y_aug = augment_mc(X_train, y_train, n_extra=min(1500, len(X_train)), seed=seed)
    model = train_elm(X_aug, y_aug, n_hidden=64, seed=seed)
    return model.predict(X_test)


def predict_ridge(X_train, y_train, X_test) -> np.ndarray:
    preds = []
    for j in range(y_train.shape[1]):
        reg = Ridge(alpha=1.0, random_state=SEED)
        reg.fit(X_train, y_train[:, j])
        preds.append(reg.predict(X_test))
    return np.column_stack(preds)


def predict_persistence(y_train_last: np.ndarray, n_test: int) -> np.ndarray:
    return np.tile(y_train_last.reshape(1, -1), (n_test, 1))


def block_bootstrap_energy_mape(
    y_true: np.ndarray, y_pred: np.ndarray, rng: np.random.Generator
) -> float:
    n = len(y_true)
    block = max(24, n // 50)
    idx = []
    while len(idx) < n:
        start = int(rng.integers(0, max(1, n - block)))
        idx.extend(range(start, min(n, start + block)))
    idx = np.array(idx[:n])
    yt = y_true[idx, 0]
    yp = y_pred[idx, 0]
    mask = yt > 1e-6
    return float(mean_absolute_percentage_error(yt[mask], yp[mask]) * 100.0)


def save_figures(results: dict) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    hold = results["holdout"]["models"]
    names = [m["name"] for m in hold]
    mapes = [m["energy_yield_mw"] for m in hold]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.barh(names, mapes, color=["#4c72b0", "#55a868", "#c44e52"])
    ax.set_xlabel("Energy-yield MAPE (%) on temporal holdout")
    ax.set_title("12-step-ahead turbine energy yield (TEY)")
    ax.invert_yaxis()
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig1_holdout_mape.png", dpi=150)
    plt.close(fig)

    ci = results["holdout"]["bootstrap_mean_mape_pct"]
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.errorbar(
        [0],
        [ci["point"]],
        yerr=[[ci["point"] - ci["p05"]], [ci["p95"] - ci["point"]]],
        fmt="o",
        capsize=6,
        color="#4c72b0",
    )
    ax.set_xticks([])
    ax.set_ylabel("Energy-yield MAPE (%)")
    resamples = results["holdout"]["bootstrap_mean_mape_pct"]["resamples"]
    ax.set_title(f"VSG+ELM block bootstrap ({resamples} resamples)")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig2_bootstrap_ci.png", dpi=150)
    plt.close(fig)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    frame = download_frame()
    X, y, _, _ = build_supervised(frame)
    train_idx, test_idx = temporal_split(len(X), HOLDOUT_FRAC)
    max_train = 6000
    if len(train_idx) > max_train:
        train_idx = train_idx[-max_train:]
    X_train, X_test = X[train_idx], X[test_idx]
    y_train, y_test = y[train_idx], y[test_idx]

    y_last = y_train[-1]
    pred_persist = predict_persistence(y_last, len(y_test))
    pred_ridge = predict_ridge(X_train, y_train, X_test)
    pred_elm = predict_elm_vsg(X_train, y_train, X_test, SEED)

    models = [
        ("persistence (last observed target)", pred_persist),
        ("ridge on ambient and turbine sensors", pred_ridge),
        ("VSG augmentation + ELM (iEMS FR-ML-01/02)", pred_elm),
    ]
    holdout_models = []
    for name, pred in models:
        metrics = mape_cols(y_test, pred)
        holdout_models.append({"name": name, **metrics})
    primary = holdout_models[0]["energy_yield_mw"]
    elm_energy = holdout_models[2]["energy_yield_mw"]

    rng = np.random.default_rng(SEED)
    boots = [block_bootstrap_energy_mape(y_test, pred_elm, rng) for _ in range(BOOTSTRAP)]
    boots.sort()
    ci = {
        "point": mape_cols(y_test, pred_elm)["energy_yield_mw"],
        "p05": float(np.percentile(boots, 5)),
        "p95": float(np.percentile(boots, 95)),
        "resamples": BOOTSTRAP,
    }

    accessed = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    payload = {
        "pack_slug": "ccus",
        "prior_decision": "JCLEPRO-D-26-42982",
        "target_journal": "Applied Energy",
        "mutex_note": (
            "Empirical public-data evaluation; distinct from live design-study JCLEPRO-D-26-42794 "
            "and from khorasan-sem steel energy (different UCI dataset and claim)."
        ),
        "dataset": {
            "name": "UCI Gas Turbine CO and NOx Emission Data Set (2013–2015 years)",
            "canonical_url": "https://archive.ics.uci.edu/dataset/551/gas+turbine+co+and+nox+emission+data+set",
            "download_url": DATA_URL,
            "licence": "CC BY 4.0",
            "accessed": accessed,
            "rows_raw": int(len(frame)),
            "supervised_rows": int(len(X)),
            "horizon_index_steps": HORIZON,
            "targets": ["turbine energy yield (TEY)", "CO2 proxy from CO (kg, illustrative)"],
        },
        "holdout": {
            "temporal": True,
            "train_rows": int(len(train_idx)),
            "test_rows": int(len(test_idx)),
            "models": holdout_models,
            "bootstrap_mean_mape_pct": ci,
            "primary_metric": "energy_yield_mw",
            "measured_significance": {
                "persistence_energy_mape_pct": primary,
                "vsg_elm_energy_mape_pct": elm_energy,
                "absolute_reduction_pct_points": float(primary - elm_energy),
            },
        },
        "reproduce_command": "python3 scripts/run_public_eval.py",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    out_path = OUT_DIR / "results.json"
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    save_figures(payload)
  # copy figures to out dir root for pack convenience
    for fig in FIG_DIR.glob("fig*.png"):
        fig_dest = OUT_DIR / fig.name
        fig_dest.write_bytes(fig.read_bytes())
    print(f"Wrote {out_path} and figures under {OUT_DIR}")


if __name__ == "__main__":
    main()