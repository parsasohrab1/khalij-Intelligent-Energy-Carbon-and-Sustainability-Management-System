from __future__ import annotations

import hashlib
import json
import platform
import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import lightgbm
import numpy as np
import pandas as pd
import sklearn
import xgboost
from sklearn.ensemble import HistGradientBoostingRegressor
from lightgbm import LGBMRegressor
from xgboost import XGBRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore", category=UserWarning)

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent.parent
DATA = REPO_ROOT / "data" / "external" / "uci_steel_851" / "Steel_industry_data.csv"
OUT = REPO_ROOT / "reports" / "public_validation" / "uci_steel_advanced"
FIG = OUT / "figures"
OUT.mkdir(parents=True, exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)

# Contextual Scope-2 scenario only: IEA reports 507 gCO2/kWh for Korean
# electricity generation in 2018. This is an annual-average factor, not a
# marginal or 15-minute grid-intensity series.
KOREA_2018_AVG_GRID_FACTOR_KG_PER_KWH = 0.507
HORIZONS = {"15min": 1, "1h": 4, "24h": 96}
TRAIN_END = 0.70
VALID_END = 0.85
SEED = 42


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def smape(y: np.ndarray, p: np.ndarray) -> float:
    den = np.abs(y) + np.abs(p)
    ratio = np.divide(2.0 * np.abs(y - p), den, out=np.zeros_like(den, dtype=float), where=den > 0)
    return float(np.mean(ratio) * 100.0)


def metrics(y: np.ndarray, p: np.ndarray, y_train: np.ndarray) -> dict:
    mae = float(mean_absolute_error(y, p))
    rmse = float(np.sqrt(mean_squared_error(y, p)))
    scale = float(np.mean(np.abs(np.diff(y_train)))) if len(y_train) > 1 else float("nan")
    return {
        "mae": mae,
        "rmse": rmse,
        "smape_pct": smape(y, p),
        "r2": float(r2_score(y, p)),
        "mase": float(mae / scale) if scale and np.isfinite(scale) else None,
    }


def load_data() -> tuple[pd.DataFrame, dict]:
    raw = pd.read_csv(DATA)
    required = [
        "date", "Usage_kWh", "Lagging_Current_Reactive.Power_kVarh",
        "Leading_Current_Reactive_Power_kVarh", "CO2(tCO2)",
        "Lagging_Current_Power_Factor", "Leading_Current_Power_Factor",
        "NSM", "WeekStatus", "Day_of_week", "Load_Type",
    ]
    missing_cols = sorted(set(required) - set(raw.columns))
    if missing_cols:
        raise ValueError(f"Missing columns: {missing_cols}")
    raw["timestamp"] = pd.to_datetime(raw["date"], format="%d/%m/%Y %H:%M", errors="raise")
    raw = raw.sort_values("timestamp").reset_index(drop=True)
    if raw["timestamp"].duplicated().any():
        raise ValueError("Duplicate timestamps detected")
    deltas = raw["timestamp"].diff().dropna()
    if not (deltas == pd.Timedelta(minutes=15)).all():
        raise ValueError("The raw time index is not a complete 15-minute sequence")
    numeric = [
        "Usage_kWh", "Lagging_Current_Reactive.Power_kVarh",
        "Leading_Current_Reactive_Power_kVarh", "CO2(tCO2)",
        "Lagging_Current_Power_Factor", "Leading_Current_Power_Factor", "NSM",
    ]
    n_missing = int(raw[numeric].isna().sum().sum())
    if n_missing:
        raise ValueError(f"Unexpected missing numeric values: {n_missing}")
    co2 = raw["CO2(tCO2)"].to_numpy(dtype=float)
    usage = raw["Usage_kWh"].to_numpy(dtype=float)
    corr = float(np.corrcoef(usage, co2)[0, 1])
    slope, intercept = np.polyfit(usage, co2, 1)
    quality = {
        "source": "UCI Machine Learning Repository, dataset 851",
        "dataset_name": "Steel Industry Energy Consumption",
        "records": int(len(raw)),
        "columns": int(len(raw.columns) - 1),
        "start": raw["timestamp"].iloc[0].isoformat(),
        "end": raw["timestamp"].iloc[-1].isoformat(),
        "frequency": "15 minutes",
        "interval_gaps": int((deltas != pd.Timedelta(minutes=15)).sum()),
        "duplicate_timestamps": int(raw["timestamp"].duplicated().sum()),
        "missing_numeric_values": n_missing,
        "usage_kwh_min": float(usage.min()),
        "usage_kwh_max": float(usage.max()),
        "usage_kwh_mean": float(usage.mean()),
        "co2_column_name": "CO2(tCO2)",
        "uci_documented_unit": "ppm (UCI variable table; label itself suggests tCO2)",
        "co2_usage_pearson_r": corr,
        "co2_usage_linear_r2": float(corr**2),
        "co2_usage_linear_slope": float(slope),
        "co2_usage_linear_intercept": float(intercept),
        "data_sha256": sha256(DATA),
        "interpretation_note": (
            "The UCI CO2(tCO2) field has inconsistent label/unit metadata and is "
            "highly collinear with Usage_kWh. It is not treated as verified physical "
            "emissions ground truth and is excluded from Scope-2 calculations."
        ),
    }
    return raw, quality


def make_feature_frame(df: pd.DataFrame, horizon: int) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Features available at forecast origin t; target is t+horizon."""
    x = pd.DataFrame(index=df.index)
    usage = df["Usage_kWh"].astype(float)
    reactive_lag = df["Lagging_Current_Reactive.Power_kVarh"].astype(float)
    reactive_lead = df["Leading_Current_Reactive_Power_kVarh"].astype(float)
    lag_pf = df["Lagging_Current_Power_Factor"].astype(float)
    lead_pf = df["Leading_Current_Power_Factor"].astype(float)

    for lag in (0, 1, 4, 96, 672):
        x[f"usage_lag_{lag}"] = usage.shift(lag)
        x[f"lagging_reactive_lag_{lag}"] = reactive_lag.shift(lag)
        x[f"leading_reactive_lag_{lag}"] = reactive_lead.shift(lag)
        x[f"lagging_pf_lag_{lag}"] = lag_pf.shift(lag)
        x[f"leading_pf_lag_{lag}"] = lead_pf.shift(lag)

    x["usage_roll_mean_4"] = usage.rolling(4, min_periods=4).mean()
    x["usage_roll_std_4"] = usage.rolling(4, min_periods=4).std()
    x["usage_roll_mean_96"] = usage.rolling(96, min_periods=96).mean()
    x["usage_roll_std_96"] = usage.rolling(96, min_periods=96).std()
    x["usage_roll_mean_672"] = usage.rolling(672, min_periods=672).mean()
    x["usage_roll_std_672"] = usage.rolling(672, min_periods=672).std()

    # Known-in-advance calendar features at the forecast target timestamp.
    future_ts = df["timestamp"].shift(-horizon)
    minute_of_day = future_ts.dt.hour * 60 + future_ts.dt.minute
    dow = future_ts.dt.dayofweek
    doy = future_ts.dt.dayofyear
    x["future_hour_sin"] = np.sin(2 * np.pi * minute_of_day / 1440.0)
    x["future_hour_cos"] = np.cos(2 * np.pi * minute_of_day / 1440.0)
    x["future_dow_sin"] = np.sin(2 * np.pi * dow / 7.0)
    x["future_dow_cos"] = np.cos(2 * np.pi * dow / 7.0)
    x["future_doy_sin"] = np.sin(2 * np.pi * doy / 365.25)
    x["future_doy_cos"] = np.cos(2 * np.pi * doy / 365.25)
    x["future_is_weekend"] = (dow >= 5).astype(float)

    y = usage.shift(-horizon).to_numpy(dtype=float)
    target_index = np.arange(len(df)) + horizon
    valid = (np.arange(len(df)) >= 672) & (target_index < len(df))
    valid &= x.notna().all(axis=1).to_numpy() & np.isfinite(y)
    return x.loc[valid].reset_index(drop=True), y[valid], target_index[valid]


def make_models():
    return {
        "Ridge": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=10.0)),
        "HistGradientBoosting": make_pipeline(
            SimpleImputer(strategy="median"),
            HistGradientBoostingRegressor(
                max_iter=250, learning_rate=0.05, max_leaf_nodes=31,
                l2_regularization=1.0, random_state=SEED,
            ),
        ),
        "LightGBM": make_pipeline(
            SimpleImputer(strategy="median"),
            LGBMRegressor(
                n_estimators=300, learning_rate=0.03, num_leaves=31,
                subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0,
                n_jobs=1, random_state=SEED, verbosity=-1,
            ),
        ),
        "XGBoost": make_pipeline(
            SimpleImputer(strategy="median"),
            XGBRegressor(
                n_estimators=300, max_depth=5, learning_rate=0.03,
                subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0,
                objective="reg:squarederror", tree_method="hist",
                n_jobs=1, random_state=SEED, verbosity=0,
            ),
        ),
    }


def baseline_prediction(series: np.ndarray, origin: np.ndarray, horizon: int, name: str) -> np.ndarray:
    if name == "Persistence":
        return series[origin]
    if name == "DailySeasonal":
        return series[origin + horizon - 96]
    if name == "WeeklySeasonal":
        return series[origin + horizon - 672]
    raise ValueError(name)


def run() -> None:
    df, quality = load_data()
    series = df["Usage_kWh"].to_numpy(dtype=float)
    all_rows = []
    validation_rows = []
    chosen_predictions = {}
    selected_models = {}

    for horizon_name, horizon in HORIZONS.items():
        X, y, target_idx = make_feature_frame(df, horizon)
        origin_idx = target_idx - horizon
        n = len(df)
        train_mask = target_idx < int(n * TRAIN_END)
        val_mask = (target_idx >= int(n * TRAIN_END)) & (target_idx < int(n * VALID_END))
        test_mask = target_idx >= int(n * VALID_END)
        X_train, y_train = X.loc[train_mask], y[train_mask]
        X_val, y_val = X.loc[val_mask], y[val_mask]
        X_test, y_test = X.loc[test_mask], y[test_mask]
        origin_test = origin_idx[test_mask]
        if min(len(y_train), len(y_val), len(y_test)) < 100:
            raise ValueError(f"Insufficient samples for horizon {horizon_name}")

        model_scores = []
        for model_name, model in make_models().items():
            model.fit(X_train, y_train)
            pred_val = np.maximum(0.0, model.predict(X_val))
            m = metrics(y_val, pred_val, y_train)
            validation_rows.append({"horizon": horizon_name, "model": model_name, **m})
            model_scores.append((m["mae"], model_name))

        best_model_name = min(model_scores)[1]
        selected_models[horizon_name] = best_model_name
        fitted_test = {}

        # Refit candidates on train+validation. The test period is never used
        # for selection or parameter tuning.
        X_trainval = pd.concat([X_train, X_val], ignore_index=True)
        y_trainval = np.concatenate([y_train, y_val])
        for model_name in make_models():
            final_model = make_models()[model_name]
            final_model.fit(X_trainval, y_trainval)
            pred_test = np.maximum(0.0, final_model.predict(X_test))
            m = metrics(y_test, pred_test, y_trainval)
            all_rows.append({"target": "Usage_kWh", "horizon": horizon_name, "model": model_name, "selected_on_validation": model_name == best_model_name, **m})
            fitted_test[model_name] = (final_model, pred_test)

        for baseline in ("Persistence", "DailySeasonal", "WeeklySeasonal"):
            pred = np.maximum(0.0, baseline_prediction(series, origin_test, horizon, baseline))
            m = metrics(y_test, pred, y_trainval)
            all_rows.append({"target": "Usage_kWh", "horizon": horizon_name, "model": baseline, "selected_on_validation": False, **m})

        final_model, best_pred = fitted_test[best_model_name]
        chosen_predictions[horizon_name] = {
            "y_true": y_test, "y_pred": best_pred, "origin": origin_test,
            "target_index": target_idx[test_mask], "model": final_model,
            "X_test": X_test, "y_train": y_trainval,
        }

    # Apply an annual-average Korean grid factor for contextual Scope-2 accounting.
    one_hour = chosen_predictions["1h"]
    y_true = one_hour["y_true"]
    y_pred = one_hour["y_pred"]
    y_train = one_hour["y_train"]
    threshold = float(np.quantile(y_train, 0.90))
    actual_high = y_true >= threshold
    predicted_high = y_pred >= threshold
    tp = int(np.sum(actual_high & predicted_high))
    fp = int(np.sum(~actual_high & predicted_high))
    fn = int(np.sum(actual_high & ~predicted_high))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    flagged = predicted_high
    flagged_actual_kwh = float(y_true[flagged].sum())
    assumed_efficiency_action = 0.05
    scenario_saved_kwh = flagged_actual_kwh * assumed_efficiency_action
    scenario_saved_kgco2 = scenario_saved_kwh * KOREA_2018_AVG_GRID_FACTOR_KG_PER_KWH
    total_test_kwh = float(y_true.sum())
    carbon = {
        "factor_kgco2_per_kwh": KOREA_2018_AVG_GRID_FACTOR_KG_PER_KWH,
        "factor_source": "IEA, Korea 2020 Energy Policy Review; 2018 generation intensity 507 gCO2/kWh",
        "factor_type": "annual-average national grid factor; not hourly or marginal",
        "test_period_forecast_energy_kwh": total_test_kwh,
        "test_period_scope2_scenario_kgco2": total_test_kwh * KOREA_2018_AVG_GRID_FACTOR_KG_PER_KWH,
        "high_demand_threshold_kwh": threshold,
        "high_demand_alert_precision": precision,
        "high_demand_alert_recall": recall,
        "high_demand_alert_f1": f1,
        "test_rows_flagged": int(flagged.sum()),
        "test_rows": int(len(y_true)),
        "illustrative_efficiency_action_fraction": assumed_efficiency_action,
        "flagged_actual_energy_kwh": flagged_actual_kwh,
        "illustrative_energy_savings_kwh": scenario_saved_kwh,
        "illustrative_scope2_savings_kgco2": scenario_saved_kgco2,
        "claim_boundary": (
            "The 5% intervention is a scenario assumption, not an observed intervention. "
            "The annual-average factor supports aggregate Scope-2 scenario accounting only; "
            "it cannot justify intraday load shifting or marginal-emissions claims."
        ),
    }

    # Paired error comparison with a moving-block bootstrap (one-day blocks)
    # to preserve short-range temporal dependence in the untouched test period.
    persistence_1h = series[one_hour["origin"]]
    pred_frame = pd.DataFrame({
        "target_timestamp": df["timestamp"].iloc[one_hour["target_index"]].to_numpy(),
        "observed_usage_kwh": y_true,
        "forecast_usage_kwh_1h": y_pred,
        "persistence_usage_kwh": persistence_1h,
        "forecast_scope2_kgco2_scenario": y_pred * KOREA_2018_AVG_GRID_FACTOR_KG_PER_KWH,
        "observed_scope2_kgco2_scenario": y_true * KOREA_2018_AVG_GRID_FACTOR_KG_PER_KWH,
        "high_demand_alert": predicted_high.astype(int),
    })
    pred_frame.to_csv(OUT / "test_predictions_1h.csv", index=False)
    abs_model = np.abs(y_true - y_pred)
    abs_persistence = np.abs(y_true - persistence_1h)
    delta_samples = []
    rng = np.random.default_rng(SEED)
    block_len = 96
    for _ in range(500):
        selected = []
        while len(selected) < len(y_true):
            start = int(rng.integers(0, max(1, len(y_true) - block_len + 1)))
            selected.extend(range(start, min(start + block_len, len(y_true))))
        selected = np.asarray(selected[:len(y_true)], dtype=int)
        delta_samples.append(float(abs_model[selected].mean() - abs_persistence[selected].mean()))
    ci_low, ci_high = np.quantile(delta_samples, [0.025, 0.975])
    bootstrap_ci = {
        "comparison": f"{selected_models['1h']} 1h MAE minus persistence 1h MAE",
        "mean_mae_difference_kwh": float(abs_model.mean() - abs_persistence.mean()),
        "ci95_low_kwh": float(ci_low),
        "ci95_high_kwh": float(ci_high),
        "bootstrap_replicates": 500,
        "block_length": block_len,
        "block_unit": "one day (96 15-minute observations)",
        "interpretation": "Negative values favour the forecast model.",
    }
    (OUT / "bootstrap_ci_1h.json").write_text(json.dumps(bootstrap_ci, indent=2), encoding="utf-8")

    co2_proxy = df["CO2(tCO2)"].to_numpy(dtype=float)
    usage_all = df["Usage_kWh"].to_numpy(dtype=float)
    quality["co2_proxy_mean"] = float(co2_proxy.mean())
    quality["co2_proxy_std"] = float(co2_proxy.std())
    quality["co2_proxy_usage_correlation"] = float(np.corrcoef(usage_all, co2_proxy)[0, 1])

    metrics_df = pd.DataFrame(all_rows)
    val_df = pd.DataFrame(validation_rows)
    metrics_df.to_csv(OUT / "test_metrics.csv", index=False)
    val_df.to_csv(OUT / "validation_model_selection.csv", index=False)
    (OUT / "data_quality.json").write_text(json.dumps(quality, indent=2), encoding="utf-8")
    (OUT / "carbon_decision_scenario.json").write_text(json.dumps(carbon, indent=2), encoding="utf-8")
    (OUT / "selected_models.json").write_text(json.dumps(selected_models, indent=2), encoding="utf-8")

    # Figure 1: one-hour test trace, final 14 days.
    test_target_idx = one_hour["target_index"]
    plot_n = min(96 * 14, len(y_true))
    x_axis = df["timestamp"].iloc[test_target_idx[-plot_n:]]
    plt.figure(figsize=(12, 4.5))
    plt.plot(x_axis, y_true[-plot_n:], label="Observed Usage_kWh", linewidth=1.0)
    plt.plot(x_axis, y_pred[-plot_n:], label="Forecast Usage_kWh (1 h)", linewidth=1.0)
    plt.title("UCI steel plant: one-hour-ahead electricity forecast (test tail)")
    plt.xlabel("Target timestamp")
    plt.ylabel("Energy per 15-minute record (kWh)")
    plt.legend()
    plt.tight_layout()
    plt.savefig(FIG / "fig1_one_hour_forecast.png", dpi=180)
    plt.close()

    # Figure 2: one-hour model comparison.
    plot_df = metrics_df[metrics_df["horizon"] == "1h"].sort_values("mae")
    plt.figure(figsize=(9, 4.8))
    plt.bar(plot_df["model"], plot_df["mae"])
    plt.xticks(rotation=25, ha="right")
    plt.ylabel("Test MAE (kWh)")
    plt.title("One-hour-ahead forecast: chronological test comparison")
    plt.tight_layout()
    plt.savefig(FIG / "fig2_model_comparison_1h.png", dpi=180)
    plt.close()

    # Figure 3: predicted vs observed scatter.
    plt.figure(figsize=(5.5, 5.5))
    plt.scatter(y_true, y_pred, s=8, alpha=0.35)
    lim = max(float(np.max(y_true)), float(np.max(y_pred)))
    plt.plot([0, lim], [0, lim], linestyle="--")
    plt.xlabel("Observed Usage_kWh")
    plt.ylabel("Forecast Usage_kWh")
    plt.title("One-hour-ahead predictions on untouched test period")
    plt.tight_layout()
    plt.savefig(FIG / "fig3_actual_vs_predicted.png", dpi=180)
    plt.close()

    # Figure 4: aggregate Scope-2 factor sensitivity.
    factors = np.array([0.4056, 0.5070, 0.6084])
    labels = ["−20%", "IEA 2018 avg.", "+20%"]
    emissions = total_test_kwh * factors
    plt.figure(figsize=(6.5, 4.2))
    plt.bar(labels, emissions)
    plt.ylabel("Scenario Scope-2 emissions (kg CO2)")
    plt.title("Annual-average grid-factor sensitivity on test-period energy")
    plt.tight_layout()
    plt.savefig(FIG / "fig4_scope2_sensitivity.png", dpi=180)
    plt.close()

    summary = {
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scikit_learn": sklearn.__version__,
            "lightgbm": lightgbm.__version__,
            "xgboost": xgboost.__version__,
            "matplotlib": matplotlib.__version__,
        },
        "data_quality": quality,
        "selected_models": selected_models,
        "test_metrics": all_rows,
        "validation_metrics": validation_rows,
        "carbon_decision_scenario": carbon,
        "bootstrap_ci_1h": bootstrap_ci,
        "method": {
            "sampling": "15-minute",
            "horizons": HORIZONS,
            "chronological_splits": {"train": "first 70%", "validation": "next 15%", "test": "final 15%"},
            "feature_policy": "Only information available at forecast origin plus known future calendar features",
            "models": ["Ridge", "HistGradientBoosting", "LightGBM", "XGBoost"],
            "baselines": ["Persistence", "DailySeasonal", "WeeklySeasonal"],
            "selection": "Minimum validation MAE; final test remains untouched",
        },
    }
    (OUT / "benchmark_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    lines = [
        "# UCI steel public-validation benchmark — machine-generated results",
        "",
        f"- Records: {quality['records']:,}; sampling: {quality['frequency']}.",
        f"- Period: {quality['start']} to {quality['end']}.",
        f"- Raw CSV SHA-256: {quality['data_sha256']}.",
        f"- UCI CO2 field vs Usage correlation: r={quality['co2_usage_pearson_r']:.4f};",
        "- This field is not treated as verified physical emissions ground truth.",
        "",
        "## Chronological test results (electricity use)",
        "",
        "| Horizon | Model | MAE | RMSE | sMAPE (%) | R² |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for row in sorted(all_rows, key=lambda z: (["15min", "1h", "24h"].index(z["horizon"]), z["mae"])):
        lines.append(
            f"| {row['horizon']} | {row['model']} | {row['mae']:.4f} | {row['rmse']:.4f} | {row['smape_pct']:.2f} | {row['r2']:.4f} |"
        )
    lines += [
        "",
        "## Carbon-accounting boundary",
        "",
        f"- Annual-average factor used for the contextual Scope-2 scenario: {KOREA_2018_AVG_GRID_FACTOR_KG_PER_KWH:.3f} kg CO2/kWh.",
        f"- One-hour high-demand alert F1: {f1:.3f} (precision {precision:.3f}; recall {recall:.3f}).",
        f"- Illustrative 5% efficiency-action scenario on forecast-flagged test intervals: {scenario_saved_kwh:.2f} kWh and {scenario_saved_kgco2:.2f} kg CO2.",
        "- These savings are scenario estimates, not measured interventions.",
        "- The annual-average factor is not a marginal or time-varying grid signal; no intraday carbon-shifting benefit is claimed.",
        "",
        "## Reproducibility",
        "",
        "Run: python research/uci_steel_public_validation/run_benchmark.py",
        "The raw UCI dataset is CC BY 4.0; see DATA_LICENSE.md.",
    ]
    (OUT / "TECHNICAL_RESULTS.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({
        "records": quality["records"],
        "selected_models": selected_models,
        "one_hour_alert_f1": f1,
        "scenario_saved_kwh": scenario_saved_kwh,
        "scenario_saved_kgco2": scenario_saved_kgco2,
        "metrics_file": str(OUT / "test_metrics.csv"),
        "summary_file": str(OUT / "benchmark_summary.json"),
    }, indent=2))


if __name__ == "__main__":
    run()
