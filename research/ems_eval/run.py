"""Evaluation of iEMS software behaviour on its own simulator (synthetic data only).

What it measures:
  A. Scope 1/2 accounting against hand arithmetic, and the scale of the carbon intensity used by
     the ML/what-if path (physics.carbon_emission_intensity) versus the accounting path.
  B. ELM forecast on a temporal hold-out versus a mean baseline and a linear baseline.
  C. Whether trusted mode refuses to train without plant data.
  D. Latency of a prediction call (NFR-PER-01: < 3 s).
Because the simulator's targets are a deterministic formula of the features, B shows that the
pipeline can learn the simulator; it is not evidence of forecast accuracy on a plant.

Usage: python research/ems_eval/run.py --out research/ems_eval/results.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import tempfile
import time

import numpy as np


async def main_async(out: str) -> dict:
    tmp = tempfile.mkdtemp()
    os.environ["ML_MODEL_DIR"] = os.path.join(tmp, "models")
    os.environ["MLFLOW_ENABLED"] = "false"
    os.environ["ML_SYNTHETIC_SAMPLES"] = "2000"
    os.environ["ML_ELM_HIDDEN"] = "48"
    from app.core.config import get_settings

    get_settings.cache_clear()
    from app.carbon.factors import factors_for
    from app.ingestion.opcua_client import simulate_plant_reading
    from app.ml.dataset import build_synthetic_dataset, train_test_split
    from app.ml.elm import train_elm
    from app.ml.metrics import multi_output_mape
    from app.ml.serve import predict_with_model
    from app.ml.train import TrustedDataError, prepare_dataset, train_model
    from app.services.carbon import compute_scopes
    from app.services.physics import carbon_emission_intensity

    res: dict = {"note": "synthetic simulator data only"}

    # A. carbon accounting
    rows = []
    for plant in ("olefin", "pta"):
        ef = factors_for(plant)
        max_err = 0.0
        ratios = []
        for i in range(3600):
            r = simulate_plant_reading(plant, elapsed_s=float(i))
            b = compute_scopes(
                fuel_gas_flow_km3h=r["fuel_gas_flow_km3h"], steam_flow_tonh=r["steam_flow_tonh"],
                electricity_power_mw=r["electricity_power_mw"], feed_flow_tonh=r["feed_flow_tonh"],
                plant_code=plant)
            s1 = r["fuel_gas_flow_km3h"] * 1000 * ef.natural_gas_kgco2_per_m3 \
                + r["steam_flow_tonh"] * ef.steam_kgco2_per_ton
            s2 = r["electricity_power_mw"] * 1000 * ef.electricity_kgco2_per_kwh
            max_err = max(max_err, abs(b.scope1_kgco2 - s1), abs(b.scope2_kgco2 - s2))
            ml = carbon_emission_intensity(r["fuel_gas_flow_km3h"], r["steam_flow_tonh"],
                                           r["electricity_power_mw"])
            ratios.append(b.carbon_intensity_kgco2_ton / ml)
        ratios = np.array(ratios)
        acc_s, ml_s = [], []
        for i in range(0, 3600, 60):
            r = simulate_plant_reading(plant, elapsed_s=float(i))
            acc_s.append(compute_scopes(
                fuel_gas_flow_km3h=r["fuel_gas_flow_km3h"], steam_flow_tonh=r["steam_flow_tonh"],
                electricity_power_mw=r["electricity_power_mw"],
                feed_flow_tonh=r["feed_flow_tonh"], plant_code=plant).carbon_intensity_kgco2_ton)
            ml_s.append(carbon_emission_intensity(
                r["fuel_gas_flow_km3h"], r["steam_flow_tonh"], r["electricity_power_mw"]))
        rows.append({
            "plant": plant, "factors_version": ef.version, "n": 3600,
            "max_abs_diff_vs_hand_kgco2": round(max_err, 3),
            "accounting_intensity_kgco2_per_t_mean": round(float(np.mean(acc_s)), 1),
            "ml_path_intensity_kgco2_per_t_mean": round(float(np.mean(ml_s)), 1),
            "ratio_accounting_over_ml_min": round(float(ratios.min()), 1),
            "ratio_accounting_over_ml_max": round(float(ratios.max()), 1),
        })
    res["A_carbon"] = rows

    # B. ELM on temporal hold-out
    ds = build_synthetic_dataset(n_samples=2000, plant_code="olefin", seed=42)
    Xtr, ytr, Xte, yte = train_test_split(ds, test_ratio=0.2, temporal=True)
    elm = train_elm(Xtr, ytr, n_hidden=48, seed=42)
    mean_pred = np.tile(ytr.mean(axis=0), (len(yte), 1))
    A = np.c_[Xtr, np.ones(len(Xtr))]
    coef, *_ = np.linalg.lstsq(A, ytr, rcond=None)
    lin_pred = np.c_[Xte, np.ones(len(Xte))] @ coef
    res["B_forecast_temporal_holdout"] = {
        "train": int(len(Xtr)), "test": int(len(Xte)),
        "elm_mape_pct": round(multi_output_mape(yte, elm.predict(Xte)), 3),
        "mean_baseline_mape_pct": round(multi_output_mape(yte, mean_pred), 3),
        "linear_baseline_mape_pct": round(multi_output_mape(yte, lin_pred), 3),
    }

    # C. trusted gate
    os.environ["ML_TRUSTED_MODE"] = "true"
    get_settings.cache_clear()
    try:
        await prepare_dataset(None, "olefin", get_settings())
        res["C_trusted_gate"] = "NOT refused"
    except TrustedDataError as e:
        res["C_trusted_gate"] = f"refused: {e}"
    os.environ["ML_TRUSTED_MODE"] = "false"
    get_settings.cache_clear()

    # D. latency
    await train_model(kind="elm", plant_code="olefin", session=None)
    feats = {k: v for k, v in simulate_plant_reading("olefin", 10.0).items()
             if k in ("electricity_power_mw", "fuel_gas_flow_km3h", "steam_flow_tonh",
                      "feed_flow_tonh", "reactor_temp_c")}
    lat = []
    for _ in range(500):
        t = time.perf_counter()
        predict_with_model(features=feats, model="elm", plant_code="olefin")
        lat.append((time.perf_counter() - t) * 1000)
    res["D_latency_ms"] = {"n": 500, "p50": round(float(np.percentile(lat, 50)), 3),
                           "p95": round(float(np.percentile(lat, 95)), 3),
                           "max": round(max(lat), 3)}
    with open(out, "w") as fh:
        json.dump(res, fh, indent=2)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="research/ems_eval/results.json")
    print(json.dumps(asyncio.run(main_async(ap.parse_args().out)), indent=1))
