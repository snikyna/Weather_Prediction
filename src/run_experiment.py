#!/usr://bin/env python3
"""Run the 24-hour weather forecasting comparison."""

from __future__ import annotations

import json
import random
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler


SEED = 2026
SPLITS = {
    "train": ("2000-01-01", "2021-12-31 23:59:59"),
    "validation": ("2022-01-01", "2023-12-31 23:59:59"),
    "test": ("2024-01-01", "2025-12-31 23:59:59"),
}


def set_seed() -> None:
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)


def load_data(path: Path) -> tuple[pd.DataFrame, pd.Series]:
    frame = pd.read_csv(path)
    frame["timestamp_utc"] = pd.to_datetime(frame["timestamp_utc"], utc=True)
    frame = frame.set_index("timestamp_utc").sort_index()
    index = pd.date_range(frame.index.min(), frame.index.max(), freq="h", tz="UTC")
    frame = frame.reindex(index)
    return frame, frame["temperature_c"]


def issue_times(split: str) -> pd.DatetimeIndex:
    start, end = SPLITS[split]
    values = pd.read_csv(Path("data/forecast_examples") / f"{split}_issue_times.csv")["issue_time"]
    return pd.DatetimeIndex(pd.to_datetime(values, utc=True))


def observed_target(temperature: pd.Series, issue: pd.Timestamp) -> float:
    return float(temperature.loc[issue + pd.Timedelta(hours=24)])


def causal_window(temperature: pd.Series, issue: pd.Timestamp) -> np.ndarray:
    window = temperature.loc[issue - pd.Timedelta(hours=167):issue].astype(float)
    return window.interpolate(method="time", limit_direction="both").to_numpy()


def climatology_fit(temperature: pd.Series, train_issues: pd.DatetimeIndex) -> dict:
    rows = []
    for issue in train_issues:
        target_time = issue + pd.Timedelta(hours=24)
        if target_time in temperature.index:
            value = temperature.loc[target_time]
            if np.isfinite(value):
                rows.append((target_time, float(value)))
    frame = pd.DataFrame(rows, columns=["time", "value"]).set_index("time")
    groups = frame.groupby([frame.index.hour, frame.index.dayofyear])["value"].mean()
    mean = float(frame["value"].mean())
    return {"groups": groups, "mean": mean}


def climatology_predict(model: dict, issues: pd.DatetimeIndex) -> np.ndarray:
    values = []
    for issue in issues:
        target = issue + pd.Timedelta(hours=24)
        key = (target.hour, target.dayofyear)
        value = model["groups"].get(key, np.nan)
        if not np.isfinite(value):
            # Average neighboring time-of-year groups in each hour.
            candidates = []
            for doy in range(1, 367):
                distance = abs(doy - target.dayofyear)
                distance = min(distance, 366 - distance)
                if distance <= 15:
                    candidate = model["groups"].get((target.hour, doy), np.nan)
                    if np.isfinite(candidate):
                        candidates.append(candidate)
            value = np.mean(candidates) if candidates else model["mean"]
        values.append(float(value))
    return np.asarray(values)


def ridge_features(temperature: pd.Series, issues: pd.DatetimeIndex) -> np.ndarray:
    lag_hours = (1, 3, 6, 12, 24, 48, 72, 168)
    rows = []
    for issue in issues:
        window = causal_window(temperature, issue)
        median = np.nanmedian(window)
        window = np.where(np.isfinite(window), window, median)
        lag_values = [window[-lag] if lag <= len(window) else window[0] for lag in lag_hours]
        hour = issue.hour
        doy = issue.dayofyear
        rows.append(lag_values + [
            np.sin(2 * np.pi * hour / 24),
            np.cos(2 * np.pi * hour / 24),
            np.sin(2 * np.pi * doy / 366),
            np.cos(2 * np.pi * doy / 366),
        ])
    return np.asarray(rows)


def y_values(temperature: pd.Series, issues: pd.DatetimeIndex) -> np.ndarray:
    return np.asarray([observed_target(temperature, issue) for issue in issues])


def mae(y: np.ndarray, pred: np.ndarray) -> float:
    return float(np.mean(np.abs(pred - y)))


def rmse(y: np.ndarray, pred: np.ndarray) -> float:
    return float(np.sqrt(np.mean((pred - y) ** 2)))


def block_bootstrap(y: np.ndarray, predictions: dict, issues: pd.DatetimeIndex, seed: int = SEED) -> dict:
    rng = np.random.default_rng(seed)
    n = len(y)
    block = 168
    starts = np.arange(0, n, block)
    replicates = 2000
    persistence = predictions["persistence"]
    base_mae = mae(y, persistence)
    differences = {}
    for name in predictions:
        if name == "persistence":
            continue
        boot = []
        for _ in range(replicates):
            chosen = rng.integers(0, len(starts), size=len(starts))
            indices = np.concatenate([
                np.arange(starts[i], min(starts[i] + block, n))
                for i in chosen
            ])
            if len(indices) > n:
                indices = indices[:n]
            diff = np.mean(np.abs(predictions[name][indices] - y[indices])
                           - np.abs(persistence[indices] - y[indices]))
            boot.append(diff)
        low, high = np.quantile(boot, [0.025, 0.975])
        differences[name] = {
            "paired_mae_difference_vs_persistence": float(mae(y, predictions[name]) - base_mae),
            "block_bootstrap_95_low": float(low),
            "block_bootstrap_95_high": float(high),
        }
    return differences


class LSTM(torch.nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.lstm = torch.nn.LSTM(input_size=5, hidden_size=32, num_layers=1, batch_first=True)
        self.head = torch.nn.Linear(32, 1)

    def forward(self, sequences: torch.Tensor) -> torch.Tensor:
        _, (hidden, _) = self.lstm(sequences)
        return self.head(hidden[-1]).squeeze(-1)


def lstm_sequences(temperature: pd.Series, issues: pd.DatetimeIndex, median: float,
                   temperature_mean: float, temperature_scale: float) -> tuple[np.ndarray, np.ndarray]:
    sequences = []
    targets = []
    for issue in issues:
        window = causal_window(temperature, issue)
        window = np.where(np.isfinite(window), window, median)
        hour = issue.hour
        doy = issue.dayofyear
        calendar = np.asarray([
            np.sin(2 * np.pi * hour / 24),
            np.cos(2 * np.pi * hour / 24),
            np.sin(2 * np.pi * doy / 366),
            np.cos(2 * np.pi * doy / 366),
        ])
        calendar_row = np.repeat(calendar.reshape(1, -1), 168, axis=0)
        sequence = np.concatenate([((window - temperature_mean) / temperature_scale)[:, None], calendar_row], axis=1)
        sequences.append(sequence)
        targets.append(observed_target(temperature, issue))
    return np.asarray(sequences, dtype=np.float32), np.asarray(targets, dtype=np.float32)


def main() -> None:
    set_seed()
    output_dir = Path("results")
    output_dir.mkdir(parents=True, exist_ok=True)

    frame, temperature = load_data(Path("data/weather_hourly_00433_2000-01-01_2025-12-31.csv"))
    train_issues = issue_times("train")
    validation_issues = issue_times("validation")
    test_issues = issue_times("test")

    train_median = float(temperature.loc[temperature.index.intersection(train_issues)].median())
    train_observed = np.asarray([
        observed_target(temperature, issue)
        for issue in train_issues
        if np.isfinite(observed_target(temperature, issue))
    ])
    temperature_mean = float(train_observed.mean())
    temperature_scale = float(train_observed.std())

    y_validation = y_values(temperature, validation_issues)
    y_test = y_values(temperature, test_issues)

    predictions = {
        "persistence": np.asarray([
            float(temperature.loc[issue]) if np.isfinite(temperature.loc[issue]) else np.nan
            for issue in test_issues
        ]),
    }

    # Hand off NaN persistence cases by excluding them at construction level.
    valid_test = np.isfinite(predictions["persistence"]) & np.isfinite(y_test)
    test_issues = test_issues[valid_test]
    y_test = y_test[valid_test]
    predictions["persistence"] = predictions["persistence"][valid_test]

    climate = climatology_fit(temperature, train_issues)
    predictions["climatology"] = climatology_predict(climate, test_issues)

    train_x = ridge_features(temperature, train_issues)
    train_y = y_values(temperature, train_issues)
    validation_x = ridge_features(temperature, validation_issues)
    y_validation = y_values(temperature, validation_issues)
    test_x = ridge_features(temperature, test_issues)

    ridge_scaler = StandardScaler()
    train_x_scaled = ridge_scaler.fit_transform(train_x)
    validation_x_scaled = ridge_scaler.transform(validation_x)
    test_x_scaled = ridge_scaler.transform(test_x)

    ridge_alpha = None
    ridge_best_mae = float("inf")
    ridge_model = None
    for alpha in (0.1, 1.0, 10.0, 100.0):
        candidate = Ridge(alpha=alpha)
        candidate.fit(train_x_scaled, train_y)
        candidate_mae = mae(y_validation, candidate.predict(validation_x_scaled))
        if candidate_mae < ridge_best_mae:
            ridge_alpha = alpha
            ridge_best_mae = candidate_mae
            ridge_model = candidate
    predictions["ridge"] = ridge_model.predict(test_x_scaled)

    # Subsample training/validation sequences at 24-hour intervals. Test remains hourly.
    train_lstm_issues = train_issues[::24]
    validation_lstm_issues = validation_issues[::24]
    train_sequences, train_targets = lstm_sequences(
        temperature, train_lstm_issues, train_median, temperature_mean, temperature_scale
    )
    validation_sequences, validation_targets = lstm_sequences(
        temperature, validation_lstm_issues, train_median, temperature_mean, temperature_scale
    )

    model = LSTM()
    optimizer = torch.optim.Adam(model.parameters(), lr=0.002)
    loss_function = torch.nn.MSELoss()
    train_tensor = torch.from_numpy(train_sequences)
    train_target_tensor = torch.from_numpy(train_targets)
    validation_tensor = torch.from_numpy(validation_sequences)

    best_state = None
    best_validation_mae = float("inf")
    generator = torch.Generator().manual_seed(SEED)
    for epoch in range(12):
        model.train()
        for start in range(0, len(train_tensor), 128):
            permutation = torch.randperm(len(train_tensor), generator=generator)
            batch_indices = permutation[start:start + 128]
            batch_x = train_tensor[batch_indices]
            batch_y = (train_target_tensor[batch_indices] - temperature_mean) / temperature_scale
            optimizer.zero_grad()
            prediction = model(batch_x)
            loss = loss_function(prediction, batch_y)
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            validation_prediction = model(validation_tensor).numpy() * temperature_scale + temperature_mean
        validation_mae = mae(validation_targets, validation_prediction)
        if validation_mae < best_validation_mae:
            best_validation_mae = validation_mae
            best_state = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}

    model.load_state_dict(best_state)
    model.eval()
    test_sequences, _ = lstm_sequences(
        temperature, test_issues, train_median, temperature_mean, temperature_scale
    )
    with torch.no_grad():
        test_prediction = model(torch.from_numpy(test_sequences)).numpy() * temperature_scale + temperature_mean
    predictions["lstm"] = test_prediction

    results = []
    metrics = {}
    for name, pred in predictions.items():
        error = pred - y_test
        metrics[name] = {
            "mae_c": mae(y_test, pred),
            "rmse_c": rmse(y_test, pred),
            "bias_c": float(np.mean(error)),
        }
        for issue, observed, estimate in zip(test_issues, y_test, pred):
            results.append({
                "issue_time": issue.isoformat(),
                "target_time": (issue + pd.Timedelta(hours=24)).isoformat(),
                "observed_c": observed,
                "model": name,
                "prediction_c": estimate,
                "error_c": estimate - observed,
            })
    pd.DataFrame(results).to_csv(output_dir / "forecast_results.csv", index=False)

    uncertainty = block_bootstrap(y_test, predictions, test_issues)
    strongest = min((name for name in metrics if name != "lstm"), key=lambda name: metrics[name]["mae_c"])
    report = {
        "seed": SEED,
        "test_samples": len(y_test),
        "excluded_test_samples": int(len(pd.read_csv("data/forecast_examples/test_issue_times.csv")) - len(y_test)),
        "ridge_alpha_selected_on_validation": ridge_alpha,
        "ridge_validation_mae_c": ridge_best_mae,
        "lstm_validation_mae_c": best_validation_mae,
        "lstm_training_subsample": "every 24th issue time",
        "metrics": metrics,
        "paired_uncertainty_vs_persistence": uncertainty,
        "strongest_baseline": strongest,
    }
    (output_dir / "metrics.json").write_text(json.dumps(report, indent=2) + "\n")

    pd.DataFrame([
        {
            "model": name,
            "mae_c": values["mae_c"],
            "rmse_c": values["rmse_c"],
            "bias_c": values["bias_c"],
        }
        for name, values in metrics.items()
    ]).to_csv(output_dir / "results_table.csv", index=False)

    plt.figure(figsize=(8, 8))
    for name, pred in predictions.items():
        plt.scatter(y_test, pred, s=2, alpha=0.15, label=name)
    limits = [min(y_test.min(), *(pred.min() for pred in predictions.values())),
              max(y_test.max(), *(pred.max() for pred in predictions.values()))]
    plt.plot(limits, limits, "k--")
    plt.xlabel("Observed temperature (C)")
    plt.ylabel("Predicted temperature (C)")
    plt.legend(markerscale=5)
    plt.tight_layout()
    plt.savefig(output_dir / "forecast_vs_observed.png", dpi=160)
    plt.close()

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
