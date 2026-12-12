#!/usr/bin/env python3
"""Run the frozen 24-hour temperature forecasting comparison."""

from __future__ import annotations

import hashlib
import json
import platform
import random
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn
import torch
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

SEED = 2026
BLOCK_BOOTSTRAP_REPLICATES = 2000
SPLITS = {
    "train": ("2000-01-01", "2021-12-31 23:00:00"),
    "validation": ("2022-01-01", "2023-12-31 23:00:00"),
    "test": ("2024-01-01", "2025-12-31 23:00:00"),
}
RIDGE_ALPHAS = (0.1, 1.0, 10.0, 100.0)
RIDGE_LAGS = (0, 1, 3, 6, 12, 24, 48, 72, 167)
LSTM_EPOCHS = 12
LSTM_BATCH_SIZE = 128
LSTM_LEARNING_RATE = 0.002
LSTM_TRAIN_SUBSAMPLE_HOURS = 6


def set_seed() -> None:
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(1)


def load_data(path: Path) -> pd.Series:
    frame = pd.read_csv(path, usecols=["timestamp_utc", "temperature_c"])
    frame["timestamp_utc"] = pd.to_datetime(frame["timestamp_utc"], utc=True, errors="raise")
    frame["temperature_c"] = pd.to_numeric(frame["temperature_c"], errors="coerce")
    if frame["timestamp_utc"].duplicated().any():
        raise ValueError("Input weather data must have unique timestamps")
    frame = frame.set_index("timestamp_utc").sort_index()
    full_index = pd.date_range(frame.index.min(), frame.index.max(), freq="h", tz="UTC")
    return frame["temperature_c"].reindex(full_index)


def load_issue_times(split: str) -> pd.DatetimeIndex:
    path = Path("data/forecast_examples") / f"{split}_issue_times.csv"
    frame = pd.read_csv(path)
    issues = pd.DatetimeIndex(pd.to_datetime(frame["issue_time"], utc=True, errors="raise"))
    if issues.empty or not issues.is_monotonic_increasing or issues.has_duplicates:
        raise ValueError(f"{split} issue times must be nonempty, ordered, and unique")
    targets = pd.DatetimeIndex(pd.to_datetime(frame["target_time"], utc=True, errors="raise"))
    expected_targets = issues + pd.Timedelta(hours=24)
    if not targets.equals(expected_targets):
        raise ValueError(f"{split} targets must be exactly 24 elapsed hours after issue")
    if (issues.minute != 0).any() or (issues.second != 0).any() or not (frame["window_length"] == 168).all():
        raise ValueError(f"{split} examples must use exact UTC hours and 168-hour windows")
    return issues


def observed_target(temperature: pd.Series, issue: pd.Timestamp) -> float:
    target_time = issue + pd.Timedelta(hours=24)
    if target_time - issue != pd.Timedelta(hours=24):
        raise AssertionError("Forecast target must be exactly 24 elapsed hours after issue")
    return float(temperature.loc[target_time])


def causal_window(temperature: pd.Series, issue: pd.Timestamp, median: float) -> np.ndarray:
    first_value = temperature.index[0]
    end_position = int((issue.value - first_value.value) // 3_600_000_000_000)
    if (
        end_position < 167
        or end_position >= len(temperature)
        or temperature.index[end_position] != issue
    ):
        raise ValueError(f"Expected a complete 168-hour timeline ending at {issue}")
    values = temperature.to_numpy(dtype=float)[end_position - 167:end_position + 1].copy()
    if len(values) != 168:
        raise ValueError(f"Expected a complete 168-hour timeline ending at {issue}")
    # Interpolation sees only values in this historical window, never after the issue time.
    observed = np.flatnonzero(np.isfinite(values))
    if not len(observed):
        return np.full(168, median, dtype=float)
    return np.interp(np.arange(168), observed, values[observed])


def issue_values(temperature: pd.Series, issues: pd.DatetimeIndex) -> np.ndarray:
    values = temperature.reindex(issues).to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("Eligible issue times must have observed temperatures")
    return values


def y_values(temperature: pd.Series, issues: pd.DatetimeIndex) -> np.ndarray:
    target_times = issues + pd.Timedelta(hours=24)
    values = temperature.reindex(target_times).to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("Eligible target times must have observed temperatures")
    return values


def persistence_predict(temperature: pd.Series, issues: pd.DatetimeIndex) -> np.ndarray:
    return issue_values(temperature, issues)


def canonical_day_of_year(timestamp: pd.Timestamp) -> int:
    if timestamp.month == 2 and timestamp.day == 29:
        return 366
    # Map every non-leap calendar date to the same 1..365 key in all years.
    reference = pd.Timestamp(year=2001, month=timestamp.month, day=timestamp.day)
    return int(reference.dayofyear)


def calendar_day_phase(timestamp: pd.Timestamp) -> float:
    if timestamp.month == 2 and timestamp.day == 29:
        return 59.5
    return float(canonical_day_of_year(timestamp))


def climatology_fit(temperature: pd.Series, train_issues: pd.DatetimeIndex) -> dict:
    target_times = train_issues + pd.Timedelta(hours=24)
    values = temperature.reindex(target_times).to_numpy(dtype=float)
    day_keys = target_times.dayofyear.to_numpy()
    leap_after_february = target_times.is_leap_year & (target_times.month > 2)
    day_keys = day_keys - leap_after_february.astype(int)
    day_keys[(target_times.month == 2) & (target_times.day == 29)] = 366
    frame = pd.DataFrame({
        "hour": target_times.hour,
        "day": day_keys,
        "value": values,
    })
    frame = frame[np.isfinite(frame["value"])]
    grouped = frame.groupby(["hour", "day"])["value"].mean()
    return {"groups": grouped, "mean": float(frame["value"].mean())}


def climatology_predict(model: dict, issues: pd.DatetimeIndex) -> np.ndarray:
    groups = model["groups"]
    predictions = []
    for issue in issues:
        target = issue + pd.Timedelta(hours=24)
        key = (target.hour, canonical_day_of_year(target))
        value = groups.get(key, np.nan)
        if not np.isfinite(value):
            # February 29 is a separate key; otherwise smooth across the 365-day year.
            doy = key[1]
            candidates = []
            for day in range(1, 366):
                distance = abs(day - doy)
                distance = min(distance, 365 - distance)
                candidate = groups.get((target.hour, day), np.nan)
                if distance <= 15 and np.isfinite(candidate):
                    candidates.append(float(candidate))
            value = np.mean(candidates) if candidates else model["mean"]
        predictions.append(float(value))
    return np.asarray(predictions, dtype=float)


def ridge_features(temperature: pd.Series, issues: pd.DatetimeIndex, median: float) -> np.ndarray:
    rows = []
    for issue in issues:
        window = causal_window(temperature, issue, median)
        lag_values = [window[-(lag + 1)] for lag in RIDGE_LAGS]
        hour_angle = 2 * np.pi * issue.hour / 24
        day_angle = 2 * np.pi * calendar_day_phase(issue) / 365
        rows.append(lag_values + [
            np.sin(hour_angle), np.cos(hour_angle), np.sin(day_angle), np.cos(day_angle),
        ])
    return np.asarray(rows, dtype=float)


def fit_ridge(
    train_features: np.ndarray,
    train_targets: np.ndarray,
    validation_features: np.ndarray,
    validation_targets: np.ndarray,
) -> tuple[StandardScaler, Ridge, float, dict[float, float]]:
    scaler = StandardScaler().fit(train_features)
    train_scaled = scaler.transform(train_features)
    validation_scaled = scaler.transform(validation_features)
    validation_maes = {}
    models = {}
    for alpha in RIDGE_ALPHAS:
        model = Ridge(alpha=alpha)
        model.fit(train_scaled, train_targets)
        models[alpha] = model
        validation_maes[alpha] = mae(validation_targets, model.predict(validation_scaled))
    selected_alpha = min(RIDGE_ALPHAS, key=validation_maes.__getitem__)
    return scaler, models[selected_alpha], selected_alpha, validation_maes


def mae(y: np.ndarray, pred: np.ndarray) -> float:
    return float(np.mean(np.abs(pred - y)))


def rmse(y: np.ndarray, pred: np.ndarray) -> float:
    return float(np.sqrt(np.mean((pred - y) ** 2)))


def validation_block_length(
    y: np.ndarray, persistence: np.ndarray, issues: pd.DatetimeIndex
) -> tuple[int, dict]:
    """Choose block length from validation absolute-persistence-error dependence only."""
    errors = pd.Series(np.abs(persistence - y), index=issues)
    autocorrelation = {}
    for lag in range(1, 337):
        shifted = errors.reindex(issues - pd.Timedelta(hours=lag))
        current = errors.to_numpy()
        prior = shifted.to_numpy()
        valid = np.isfinite(current) & np.isfinite(prior)
        if valid.sum() < 3 or np.std(current[valid]) == 0 or np.std(prior[valid]) == 0:
            correlation = 0.0
        else:
            correlation = float(np.corrcoef(current[valid], prior[valid])[0, 1])
        autocorrelation[lag] = correlation
    chosen = 336
    for lag in range(1, 334):
        if all(abs(autocorrelation[following]) < 0.1 for following in range(lag, lag + 3)):
            chosen = max(24, int(np.ceil(lag / 24) * 24))
            break
    return chosen, {
        "selection_data": "validation absolute persistence errors only",
        "rule": "first of three consecutive hourly autocorrelations below 0.10 in absolute value, rounded up to 24-hour blocks; minimum 24h, maximum 336h",
        "selected_block_hours": chosen,
        "acf_at_selected_lag_and_next_two": [autocorrelation.get(chosen + step) for step in range(3)],
    }


class LSTM(torch.nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.lstm = torch.nn.LSTM(input_size=5, hidden_size=32, num_layers=1, batch_first=True)
        self.head = torch.nn.Linear(32, 1)

    def forward(self, sequences: torch.Tensor) -> torch.Tensor:
        _, (hidden, _) = self.lstm(sequences)
        return self.head(hidden[-1]).squeeze(-1)


def lstm_sequences(
    temperature: pd.Series,
    issues: pd.DatetimeIndex,
    median: float,
    target_mean: float,
    target_scale: float,
) -> tuple[np.ndarray, np.ndarray]:
    sequences = []
    targets = []
    for issue in issues:
        window = causal_window(temperature, issue, median)
        hour_angle = 2 * np.pi * issue.hour / 24
        day_angle = 2 * np.pi * calendar_day_phase(issue) / 365
        calendar = np.asarray([
            np.sin(hour_angle), np.cos(hour_angle), np.sin(day_angle), np.cos(day_angle),
        ])
        calendar_rows = np.repeat(calendar[None, :], 168, axis=0)
        sequences.append(np.column_stack([
            (window - target_mean) / target_scale,
            calendar_rows,
        ]))
        targets.append(observed_target(temperature, issue))
    return np.asarray(sequences, dtype=np.float32), np.asarray(targets, dtype=np.float32)


def fit_lstm(
    temperature: pd.Series,
    train_issues: pd.DatetimeIndex,
    validation_issues: pd.DatetimeIndex,
    median: float,
    target_mean: float,
    target_scale: float,
) -> tuple[LSTM, dict]:
    # Offset the regular subsample so training covers four UTC hours per day.
    train_sample = train_issues[SEED % LSTM_TRAIN_SUBSAMPLE_HOURS::LSTM_TRAIN_SUBSAMPLE_HOURS]
    validation_offset = SEED % LSTM_TRAIN_SUBSAMPLE_HOURS
    validation_sample = validation_issues[
        validation_offset::LSTM_TRAIN_SUBSAMPLE_HOURS
    ]
    train_x, train_y = lstm_sequences(temperature, train_sample, median, target_mean, target_scale)
    validation_x, validation_y = lstm_sequences(
        temperature, validation_sample, median, target_mean, target_scale
    )
    model = LSTM()
    optimizer = torch.optim.Adam(model.parameters(), lr=LSTM_LEARNING_RATE)
    loss_function = torch.nn.MSELoss()
    x_tensor = torch.from_numpy(train_x)
    y_tensor = torch.from_numpy((train_y - target_mean) / target_scale)
    validation_tensor = torch.from_numpy(validation_x)
    generator = torch.Generator().manual_seed(SEED)
    best_state = None
    best_epoch = 0
    best_validation_mae = float("inf")
    history = []
    for epoch in range(1, LSTM_EPOCHS + 1):
        model.train()
        permutation = torch.randperm(len(x_tensor), generator=generator)
        for start in range(0, len(x_tensor), LSTM_BATCH_SIZE):
            batch_indices = permutation[start:start + LSTM_BATCH_SIZE]
            optimizer.zero_grad()
            prediction = model(x_tensor[batch_indices])
            loss = loss_function(prediction, y_tensor[batch_indices])
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            validation_prediction = (
                model(validation_tensor).numpy() * target_scale + target_mean
            )
        validation_mae = mae(validation_y, validation_prediction)
        history.append(validation_mae)
        if validation_mae < best_validation_mae:
            best_validation_mae = validation_mae
            best_epoch = epoch
            best_state = {
                key: value.detach().cpu().clone()
                for key, value in model.state_dict().items()
            }
    if best_state is None:
        raise RuntimeError("LSTM did not produce a validation checkpoint")
    model.load_state_dict(best_state)
    model.eval()
    return model, {
        "selected_epoch_on_validation": best_epoch,
        "validation_mae_c": best_validation_mae,
        "validation_mae_by_epoch_c": history,
        "train_samples": int(len(train_sample)),
        "validation_samples": int(len(validation_sample)),
    }


def lstm_predict(
    model: LSTM,
    temperature: pd.Series,
    issues: pd.DatetimeIndex,
    median: float,
    target_mean: float,
    target_scale: float,
) -> np.ndarray:
    sequences, _ = lstm_sequences(temperature, issues, median, target_mean, target_scale)
    predictions = []
    with torch.no_grad():
        for start in range(0, len(sequences), 256):
            batch = torch.from_numpy(sequences[start:start + 256])
            predictions.extend((model(batch).numpy() * target_scale + target_mean).tolist())
    return np.asarray(predictions, dtype=float)


def paired_block_bootstrap(
    y: np.ndarray,
    predictions: dict[str, np.ndarray],
    issues: pd.DatetimeIndex,
    strongest_baseline: str,
    block_hours: int,
) -> dict:
    n = len(y)
    if n < block_hours:
        raise ValueError("Test split is shorter than the validation-selected bootstrap block")
    start = issues[0].floor("h")
    end = issues[-1]
    block_starts = pd.date_range(start, end, freq="h", tz="UTC")
    issue_ns = issues.asi8
    block_ns = block_hours * 3_600_000_000_000
    blocks = []
    for block_start in block_starts:
        left = np.searchsorted(issue_ns, block_start.value, side="left")
        right = np.searchsorted(issue_ns, block_start.value + block_ns, side="left")
        if right > left:
            blocks.append(np.arange(left, right, dtype=int))
    rng = np.random.default_rng(SEED)
    comparisons = {name: "persistence" for name in predictions if name != "persistence"}
    comparisons["lstm_vs_strongest_validation_baseline"] = strongest_baseline
    candidate_names = {
        label: "lstm" if label == "lstm_vs_strongest_validation_baseline" else label
        for label in comparisons
    }
    samples = {
        label: np.empty(BLOCK_BOOTSTRAP_REPLICATES, dtype=float)
        for label in comparisons
    }
    for replicate in range(BLOCK_BOOTSTRAP_REPLICATES):
        chosen: list[np.ndarray] = []
        count = 0
        while count < n:
            block = blocks[int(rng.integers(0, len(blocks)))]
            chosen.append(block)
            count += len(block)
        indices = np.concatenate(chosen)[:n]
        for label, reference_name in comparisons.items():
            candidate_name = candidate_names[label]
            samples[label][replicate] = np.mean(
                np.abs(predictions[candidate_name][indices] - y[indices])
                - np.abs(predictions[reference_name][indices] - y[indices])
            )
    output = {}
    for label, reference_name in comparisons.items():
        candidate_name = candidate_names[label]
        point = float(np.mean(
            np.abs(predictions[candidate_name] - y)
            - np.abs(predictions[reference_name] - y)
        ))
        low, high = np.quantile(samples[label], [0.025, 0.975])
        output[label] = {
            "candidate": candidate_name,
            "reference": reference_name,
            "paired_mae_difference_c": point,
            "block_bootstrap_95_ci_c": [float(low), float(high)],
            "bootstrap_replicates": BLOCK_BOOTSTRAP_REPLICATES,
            "confidence_interval": "percentile",
            "resampling": "same moving chronological blocks across every comparison",
        }
    return output


def metric_summary(y: np.ndarray, prediction: np.ndarray) -> dict:
    error = prediction - y
    return {
        "mae_c": mae(y, prediction),
        "rmse_c": rmse(y, prediction),
        "bias_c": float(np.mean(error)),
    }


def validate_common_test_samples(
    issues: pd.DatetimeIndex,
    targets: np.ndarray,
    predictions: dict[str, np.ndarray],
) -> None:
    if issues.empty or not issues.is_monotonic_increasing or issues.has_duplicates:
        raise ValueError("Common test issue times must be nonempty, ordered, and unique")
    if len(targets) != len(issues) or not np.isfinite(targets).all():
        raise ValueError("Every common test issue must have one finite observed target")
    for name, values in predictions.items():
        if len(values) != len(issues) or not np.isfinite(values).all():
            raise ValueError(f"{name} must predict every common test issue with finite values")


def breakdowns(
    y: np.ndarray, predictions: dict[str, np.ndarray], issues: pd.DatetimeIndex
) -> dict:
    seasons = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
               6: "summer", 7: "summer", 8: "summer", 9: "autumn", 10: "autumn", 11: "autumn"}
    result = {"meteorological_season": {}, "utc_hour": {}}
    groups = {
        "meteorological_season": np.asarray([seasons[issue.month] for issue in issues]),
        "utc_hour": np.asarray([str(issue.hour).zfill(2) for issue in issues]),
    }
    for dimension, labels in groups.items():
        for label in sorted(set(labels)):
            selected = labels == label
            result[dimension][label] = {
                "samples": int(selected.sum()),
                "models": {
                    name: metric_summary(y[selected], prediction[selected])
                    for name, prediction in predictions.items()
                },
            }
    return result


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    set_seed()
    output_dir = Path("results")
    output_dir.mkdir(parents=True, exist_ok=True)
    data_path = Path("data/weather_hourly_00433_2000-01-01_2025-12-31.csv")
    temperature = load_data(data_path)
    train_issues = load_issue_times("train")
    validation_issues = load_issue_times("validation")
    test_issues = load_issue_times("test")

    # Fit every preprocessing/model choice on training data; use validation only for selection.
    train_targets = y_values(temperature, train_issues)
    temperature_median = float(np.median(train_targets))
    target_mean = float(np.mean(train_targets))
    target_scale = float(np.std(train_targets))
    if not np.isfinite(target_scale) or target_scale == 0:
        raise ValueError("Training-target scale must be finite and positive")

    validation_targets = y_values(temperature, validation_issues)
    validation_predictions: dict[str, np.ndarray] = {
        "persistence": persistence_predict(temperature, validation_issues),
    }
    climate = climatology_fit(temperature, train_issues)
    validation_predictions["climatology"] = climatology_predict(climate, validation_issues)

    train_x = ridge_features(temperature, train_issues, temperature_median)
    validation_x = ridge_features(temperature, validation_issues, temperature_median)
    ridge_scaler, ridge_model, ridge_alpha, ridge_validation_maes = fit_ridge(
        train_x, train_targets, validation_x, validation_targets
    )
    ridge_validation_mae = ridge_validation_maes[ridge_alpha]
    validation_predictions["ridge"] = ridge_model.predict(ridge_scaler.transform(validation_x))

    lstm_model, lstm_selection = fit_lstm(
        temperature, train_issues, validation_issues,
        temperature_median, target_mean, target_scale,
    )
    validation_predictions["lstm"] = lstm_predict(
        lstm_model, temperature,
        validation_issues[
            SEED % LSTM_TRAIN_SUBSAMPLE_HOURS::LSTM_TRAIN_SUBSAMPLE_HOURS
        ],
        temperature_median, target_mean, target_scale,
    )
    # LSTM epoch selection uses its six-hour validation sample; align the other validation
    # scores on that same sample before choosing the strongest baseline.
    baseline_validation = {
        "persistence": persistence_predict(
            temperature,
            validation_issues[
                SEED % LSTM_TRAIN_SUBSAMPLE_HOURS::LSTM_TRAIN_SUBSAMPLE_HOURS
            ],
        ),
        "climatology": climatology_predict(
            climate,
            validation_issues[
                SEED % LSTM_TRAIN_SUBSAMPLE_HOURS::LSTM_TRAIN_SUBSAMPLE_HOURS
            ],
        ),
        "ridge": ridge_model.predict(ridge_scaler.transform(ridge_features(
            temperature,
            validation_issues[
                SEED % LSTM_TRAIN_SUBSAMPLE_HOURS::LSTM_TRAIN_SUBSAMPLE_HOURS
            ],
            temperature_median,
        ))),
    }
    baseline_y = y_values(
        temperature,
        validation_issues[
            SEED % LSTM_TRAIN_SUBSAMPLE_HOURS::LSTM_TRAIN_SUBSAMPLE_HOURS
        ],
    )
    strongest_baseline = min(
        baseline_validation,
        key=lambda name: mae(baseline_y, baseline_validation[name]),
    )
    block_hours, block_selection = validation_block_length(
        validation_targets,
        validation_predictions["persistence"],
        validation_issues,
    )

    freeze = {
        "status": "frozen_before_test_scoring",
        "seed": SEED,
        "data_sha256": sha256(data_path),
        "split_cutoffs_by_issue_time_utc": SPLITS,
        "sample_counts": {
            "train": len(train_issues), "validation": len(validation_issues), "test": len(test_issues),
        },
        "test_issue_times_sha256": hashlib.sha256(
            "\n".join(issue.isoformat() for issue in test_issues).encode()
        ).hexdigest(),
        "preprocessing": {
            "training_target_median_c": temperature_median,
            "training_target_mean_c": target_mean,
            "training_target_std_c": target_scale,
            "missing_history": "time interpolation only within issue's causal 168-hour window; remaining values use training-target median",
            "day_of_year": "non-leap dates mapped to canonical 1..365; February 29 retained as key 366",
        },
        "ridge": {"lags_hours_before_issue": list(RIDGE_LAGS), "alpha_grid": list(RIDGE_ALPHAS),
                  "validation_mae_by_alpha_c": ridge_validation_maes,
                  "selected_alpha_on_validation": ridge_alpha, "validation_mae_c": ridge_validation_mae},
        "lstm": {"hidden_size": 32, "layers": 1, "epochs_max": LSTM_EPOCHS,
                 "learning_rate": LSTM_LEARNING_RATE, "batch_size": LSTM_BATCH_SIZE,
                 "training_subsample_every_hours": LSTM_TRAIN_SUBSAMPLE_HOURS,
                 **lstm_selection},
        "strongest_baseline_selected_on_validation": strongest_baseline,
        "bootstrap": {**block_selection, "replicates": BLOCK_BOOTSTRAP_REPLICATES, "seed": SEED},
        "runtime": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
                    "scikit_learn": sklearn.__version__, "torch": torch.__version__, "matplotlib": matplotlib.__version__},
    }
    (output_dir / "frozen_configuration.json").write_text(json.dumps(freeze, indent=2) + "\n")

    # Test targets and predictions are accessed only after the fit/tuning choices are frozen.
    y_test = y_values(temperature, test_issues)
    predictions: dict[str, np.ndarray] = {
        "persistence": persistence_predict(temperature, test_issues),
        "climatology": climatology_predict(climate, test_issues),
    }
    test_x = ridge_scaler.transform(ridge_features(temperature, test_issues, temperature_median))
    predictions["ridge"] = ridge_model.predict(test_x)
    predictions["lstm"] = lstm_predict(
        lstm_model, temperature, test_issues, temperature_median, target_mean, target_scale
    )
    validate_common_test_samples(test_issues, y_test, predictions)

    metrics = {name: metric_summary(y_test, prediction) for name, prediction in predictions.items()}
    bootstrap = paired_block_bootstrap(
        y_test, predictions, test_issues, strongest_baseline, block_hours,
    )
    test_comparisons = {
        "lstm_vs_persistence": bootstrap["lstm"],
        "lstm_vs_strongest_validation_baseline":
            bootstrap["lstm_vs_strongest_validation_baseline"],
    }

    audit = json.loads(Path("data/forecast_examples/dataset_audit.json").read_text())
    report = {
        "station": "DWD Berlin-Tempelhof 00433",
        "forecast_offset_hours": 24,
        "input_window_hours": 168,
        "seed": SEED,
        "test_samples_common_to_all_models": len(test_issues),
        "excluded_test_samples": audit["splits"]["test"].get("excluded_issue_missing", 0)
            + audit["splits"]["test"]["excluded_target_missing"]
            + audit["splits"]["test"]["excluded_target_out_of_split"]
            + audit["splits"]["test"]["excluded_window_out_of_bounds"],
        "test_exclusions": {
            "issue_temperature_missing": audit["splits"]["test"].get("excluded_issue_missing", 0),
            "target_temperature_missing": audit["splits"]["test"]["excluded_target_missing"],
            "target_outside_test_split": audit["splits"]["test"]["excluded_target_out_of_split"],
            "window_out_of_bounds": audit["splits"]["test"]["excluded_window_out_of_bounds"],
        },
        "test_issue_time_range_utc": [test_issues[0].isoformat(), test_issues[-1].isoformat()],
        "ridge_alpha_selected_on_validation": ridge_alpha,
        "ridge_validation_mae_c": ridge_validation_mae,
        "lstm_validation_selection": lstm_selection,
        "strongest_baseline_selected_on_validation": strongest_baseline,
        "baseline_validation_mae_c": {
            name: mae(baseline_y, values)
            for name, values in baseline_validation.items()
        },
        "metrics": metrics,
        "paired_block_bootstrap_vs_persistence": bootstrap,
        "lstm_paired_test_comparisons": test_comparisons,
        "season_and_hour_breakdowns": breakdowns(y_test, predictions, test_issues),
        "frozen_configuration": "results/frozen_configuration.json",
        "bootstrap_block_hours_selected_on_validation": block_hours,
    }

    rows = []
    for model_name, estimates in predictions.items():
        for issue, observed, estimate in zip(test_issues, y_test, estimates):
            target = issue + pd.Timedelta(hours=24)
            rows.append({
                "issue_time": issue.isoformat(), "target_time": target.isoformat(),
                "observed_c": observed, "model": model_name,
                "prediction_c": estimate, "error_c": estimate - observed,
            })
    results_frame = pd.DataFrame(rows)
    if not (pd.to_datetime(results_frame["target_time"], utc=True)
            - pd.to_datetime(results_frame["issue_time"], utc=True)
            == pd.Timedelta(hours=24)).all():
        raise AssertionError("Every saved target must be exactly 24 hours after issue")
    pd.DataFrame(rows).to_csv(output_dir / "forecast_results.csv", index=False)
    pd.DataFrame([{"model": name, **values} for name, values in metrics.items()]).to_csv(
        output_dir / "results_table.csv", index=False
    )
    (output_dir / "metrics.json").write_text(json.dumps(report, indent=2) + "\n")

    figure, axis = plt.subplots(figsize=(8, 8))
    for name, prediction in predictions.items():
        axis.scatter(y_test, prediction, s=2, alpha=0.15, label=name)
    limits = [min(y_test.min(), *(prediction.min() for prediction in predictions.values())),
              max(y_test.max(), *(prediction.max() for prediction in predictions.values()))]
    axis.plot(limits, limits, "k--", linewidth=1)
    axis.set(xlabel="Observed temperature (°C)", ylabel="Predicted temperature (°C)",
             title="24-hour forecast on common 2024–2025 test issue times")
    axis.legend(markerscale=5)
    figure.tight_layout()
    figure.savefig(output_dir / "forecast_vs_observed.png", dpi=160)
    plt.close(figure)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
