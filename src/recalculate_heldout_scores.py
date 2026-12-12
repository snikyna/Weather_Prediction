#!/usr/bin/env python3
"""Recalculate held-out scores from saved predictions and raw DWD observations."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/weather_hourly_00433_2000-01-01_2025-12-31.csv"
PREDICTIONS = ROOT / "results/forecast_results.csv"
OUTPUT = ROOT / "results"


def main() -> None:
    observations = pd.read_csv(DATA)
    observations["timestamp_utc"] = pd.to_datetime(observations["timestamp_utc"], utc=True)
    observations = observations.set_index("timestamp_utc")

    forecasts = pd.read_csv(PREDICTIONS)
    forecasts["issue_time"] = pd.to_datetime(forecasts["issue_time"], utc=True)
    forecasts["target_time"] = pd.to_datetime(forecasts["target_time"], utc=True)

    offset_ok = (forecasts["target_time"] - forecasts["issue_time"]) == pd.Timedelta(hours=24)
    if not offset_ok.all():
        raise ValueError("A forecast row does not have an exact 24-hour issue-to-target offset")

    joined = forecasts.join(
        observations[["temperature_c"]].rename(columns={"temperature_c": "raw_target_c"}),
        on="target_time",
        how="left",
    )
    joined = joined.join(
        observations[["temperature_c"]].rename(columns={"temperature_c": "raw_issue_c"}),
        on="issue_time",
        how="left",
    )
    valid_target = joined["raw_target_c"].notna()
    valid_issue = joined["raw_issue_c"].notna()
    valid = valid_target & valid_issue
    joined = joined.loc[valid].copy()

    target_mismatch = (joined["observed_c"] - joined["raw_target_c"]).abs()
    if (target_mismatch > 1e-9).any():
        raise ValueError("A saved observed value does not match raw DWD target temperature")

    rows = []
    for model, frame in joined.groupby("model", sort=False):
        error = frame["prediction_c"] - frame["raw_target_c"]
        mae = float(error.abs().mean())
        rmse = float((error.pow(2).mean()) ** 0.5)
        bias = float(error.mean())
        rows.append({
            "model": model,
            "mae_c": mae,
            "rmse_c": rmse,
            "mean_signed_error_c": bias,
        })

    table = pd.DataFrame(rows).set_index("model")
    strongest = table.drop(index="lstm", errors="ignore")["mae_c"].idxmin()
    lstm_mae = float(table.loc["lstm", "mae_c"])
    strongest_mae = float(table.loc[strongest, "mae_c"])
    absolute_difference = lstm_mae - strongest_mae
    percentage_difference = absolute_difference / strongest_mae * 100

    report = {
        "included_forecast_rows": int(len(joined)),
        "included_unique_issue_target_pairs": int(joined[["issue_time", "target_time"]].drop_duplicates().shape[0]),
        "models_scored": len(table),
        "strongest_baseline": strongest,
        "metrics": table.to_dict(orient="index"),
        "lstm_absolute_mae_difference_vs_strongest_c": absolute_difference,
        "lstm_percentage_mae_difference_vs_strongest": percentage_difference,
    }
    (OUTPUT / "independent_metrics.json").write_text(json.dumps(report, indent=2) + "\n")
    table.to_csv(OUTPUT / "independent_results_table.csv")

    lstm = joined.loc[joined["model"] == "lstm"].sort_values("issue_time")
    first_issue = lstm["issue_time"].min()
    week_end = first_issue + pd.Timedelta(days=7)
    week = lstm[(lstm["issue_time"] >= first_issue) & (lstm["issue_time"] < week_end)]

    plt.figure(figsize=(10, 5))
    plt.plot(week["target_time"], week["raw_target_c"], marker="o", linewidth=1.5, label="Observed")
    plt.plot(week["target_time"], week["prediction_c"], marker="o", linewidth=1.5, alpha=0.8, label="LSTM")
    plt.xlabel("Target time (UTC)")
    plt.ylabel("Temperature (°C)")
    plt.title("Held-out test week: observed versus LSTM")
    plt.legend()
    plt.grid(alpha=0.2)
    plt.tight_layout()
    plt.savefig(OUTPUT / "heldout_test_week_observed_vs_lstm.png", dpi=160)
    plt.close()

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
