#!/usr/bin/env python3
"""Build leakage-safe 24-hour temperature forecast examples.

The output is a table of issue/target timestamp pairs.  Missing input values
are retained as missing and are counted in the audit; they are deliberately
not imputed here.  Missing target values exclude an example.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


SPLITS = {
    "train": ("2000-01-01", "2021-12-31 23:00:00"),
    "validation": ("2022-01-01", "2023-12-31 23:00:00"),
    "test": ("2024-01-01", "2025-12-31 23:00:00"),
}

OFFSET_HOURS = 24
WINDOW_HOURS = 168


def build(input_path: Path, output_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    frame = pd.read_csv(input_path)
    if "timestamp_utc" not in frame or "temperature_c" not in frame:
        raise ValueError("Input CSV must contain timestamp_utc and temperature_c columns")
    raw_input_rows = len(frame)

    frame["timestamp_utc"] = pd.to_datetime(frame["timestamp_utc"], utc=True, errors="coerce")
    if frame["timestamp_utc"].isna().any():
        raise ValueError("timestamp_utc contains invalid or missing timestamps")
    frame["temperature_c"] = pd.to_numeric(frame["temperature_c"], errors="coerce")
    missing_input_values = int(frame["temperature_c"].isna().sum())

    duplicate_timestamps = int(frame["timestamp_utc"].duplicated(keep="first").sum())
    frame = frame.set_index("timestamp_utc").sort_index()
    frame = frame.groupby(level=0, sort=True).agg("mean")
    frame = frame[["temperature_c"]]
    full_index = pd.date_range(frame.index.min(), frame.index.max(), freq="h", tz="UTC")
    missing_timeline_slots = int(full_index.size - len(frame))
    frame = frame.reindex(full_index)
    temperature = frame["temperature_c"]

    split_counts = {}
    pair_sets = {}
    issue_sets = {}
    target_sets = {}
    for name, (start, end) in SPLITS.items():
        split_start = pd.Timestamp(start, tz="UTC")
        split_end = pd.Timestamp(end, tz="UTC")
        issue_times = full_index[(full_index >= split_start) & (full_index <= split_end)]
        eligible = []
        excluded_target_missing = 0
        excluded_issue_missing = 0
        excluded_target_out_of_split = 0
        excluded_window_out_of_bounds = 0
        window_missing_count = 0

        for issue in issue_times:
            target_time = issue + pd.Timedelta(hours=OFFSET_HOURS)
            if target_time > split_end or target_time < split_start:
                excluded_target_out_of_split += 1
                continue
            if pd.isna(temperature.loc[issue]):
                excluded_issue_missing += 1
                continue
            if target_time not in temperature.index or pd.isna(temperature.loc[target_time]):
                excluded_target_missing += 1
                continue
            window_start = issue - pd.Timedelta(hours=WINDOW_HOURS - 1)
            window = temperature.loc[window_start:issue]
            if len(window) != 168:
                excluded_window_out_of_bounds += 1
                continue
            expected_index = pd.date_range(window_start, issue, freq="h", tz="UTC")
            if not window.index.equals(expected_index):
                excluded_window_out_of_bounds += 1
                continue
            window_missing_count += int(window.isna().sum())
            eligible.append({
                "issue_time": issue.isoformat(),
                "target_time": target_time.isoformat(),
                "window_start": window_start.isoformat(),
                "window_end": issue.isoformat(),
                "window_length": len(window),
                "window_missing_count": int(window.isna().sum()),
            })

        split_counts[name] = {
            "issue_start": issue_times.min().isoformat(),
            "issue_end": issue_times.max().isoformat(),
            "eligible_issue_times": len(eligible),
            "eligible_examples": len(eligible),
            "excluded_issue_missing": excluded_issue_missing,
            "excluded_target_missing": excluded_target_missing,
            "excluded_missing_target": excluded_target_missing,
            "excluded_target_out_of_split": excluded_target_out_of_split,
            "excluded_window_out_of_bounds": excluded_window_out_of_bounds,
            "excluded_window_missing_values": 0,
            "missing_values_inside_eligible_windows": window_missing_count,
            "target_observed": True,
            "target_within_split": True,
        }
        columns = [
            "issue_time", "target_time", "window_start", "window_end",
            "window_length", "window_missing_count",
        ]
        pd.DataFrame(eligible, columns=columns).to_csv(
            output_dir / f"{name}_issue_times.csv", index=False
        )
        pair_sets[name] = {(row["issue_time"], row["target_time"]) for row in eligible}
        issue_sets[name] = {row["issue_time"] for row in eligible}
        target_sets[name] = {row["target_time"] for row in eligible}

    pair_intersections = {}
    issue_intersections = {}
    target_intersections = {}
    names = list(SPLITS)
    for i, left in enumerate(names):
        for right in names[i + 1:]:
            pair_intersections[f"{left}_{right}"] = len(pair_sets[left] & pair_sets[right])
            issue_intersections[f"{left}_{right}"] = len(issue_sets[left] & issue_sets[right])
            target_intersections[f"{left}_{right}"] = len(target_sets[left] & target_sets[right])

    report = {
        "timezone": "UTC",
        "input_rows": raw_input_rows,
        "timeline_start": full_index.min().isoformat(),
        "timeline_end": full_index.max().isoformat(),
        "offset_hours": OFFSET_HOURS,
        "window_hours": WINDOW_HOURS,
        "inclusive_window_length": True,
        "duplicate_timestamps_resolved_by_temperature_mean": duplicate_timestamps,
        "missing_input_values": missing_input_values,
        "missing_timeline_slots": missing_timeline_slots,
        "missing_temperature_slots_after_timeline_alignment": int(temperature.isna().sum()),
        "missing_input_policy": "allowed and retained; never silently excluded",
        "missing_target_policy": "missing targets exclude the example",
        "training_only_imputation_plan": {
            "fit_in": "training split only",
            "fit_on_training_only": True,
            "procedure": "Interpolate missing temperatures only within each causal 168-hour window, then fill any remaining window values with the observed-training-temperature median; fit/freeze the median using 2000-2021 training targets only",
            "validation_and_test_medians": "must not be fitted or updated",
            "implemented_in_this_phase": False,
        },
        "splits": split_counts,
        "boundary_audit": {
            "eligible_issue_times_do_not_overlap": all(v == 0 for v in issue_intersections.values()),
            "eligible_target_times_do_not_overlap": all(v == 0 for v in target_intersections.values()),
            "issue_target_pairs_do_not_overlap": all(v == 0 for v in pair_intersections.values()),
            "issue_target_pair_overlap_counts": pair_intersections,
            "issue_time_overlap_counts": issue_intersections,
            "target_time_overlap_counts": target_intersections,
        },
    }
    (output_dir / "dataset_audit.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("data/weather_hourly_00433_2000-01-01_2025-12-31.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/forecast_examples"))
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    report = build(args.input, args.output_dir)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
