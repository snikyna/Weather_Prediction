import csv
import shutil
import unittest
from datetime import timedelta
from pathlib import Path

import pandas as pd

from build_forecast_dataset import OFFSET_HOURS, SPLITS, WINDOW_HOURS, build


class ForecastDatasetTests(unittest.TestCase):
    def setUp(self):
        start = pd.Timestamp("2021-12-25", tz="UTC")
        timestamps = pd.date_range(
            start,
            pd.Timestamp("2022-01-04", tz="UTC"),
            freq="h",
        )
        temperatures = [float(i % 20) for i in range(len(timestamps))]
        temperatures[10] = float("nan")
        temperatures[200] = float("nan")
        frame = pd.DataFrame({
            "timestamp_utc": timestamps.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "temperature_c": temperatures,
        })
        self.temp_dir = Path("src/.test_forecast_dataset")
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.input_path = self.temp_dir / "weather.csv"
        frame.to_csv(self.input_path, index=False)
        self.output_dir = self.temp_dir / "forecast"
        self.report = build(self.input_path, self.output_dir)

    def tearDown(self):
        shutil.rmtree(self.temp_dir)

    def test_offset_window_and_timezone(self):
        self.assertEqual(self.report["offset_hours"], OFFSET_HOURS)
        self.assertEqual(self.report["window_hours"], WINDOW_HOURS)
        self.assertEqual(self.report["timezone"], "UTC")
        for split_name in SPLITS:
            path = self.output_dir / f"{split_name}_issue_times.csv"
            with path.open(newline="") as handle:
                rows = list(csv.DictReader(handle))
            for row in rows:
                issue = pd.Timestamp(row["issue_time"])
                target = pd.Timestamp(row["target_time"])
                window_start = pd.Timestamp(row["window_start"])
                window_end = pd.Timestamp(row["window_end"])
                self.assertEqual(target - issue, timedelta(hours=24))
                self.assertEqual(window_end - window_start, timedelta(hours=167))
                self.assertEqual(int(row["window_length"]), 168)
                self.assertTrue(issue.tzinfo is not None)
                self.assertEqual(str(issue.tz), "UTC")

    def test_no_boundary_overlap_and_split_isolation(self):
        pair_sets = {}
        for split_name in SPLITS:
            rows = pd.read_csv(self.output_dir / f"{split_name}_issue_times.csv")
            pairs = set(zip(rows["issue_time"], rows["target_time"]))
            pair_sets[split_name] = pairs

            for issue_text, target_text in pairs:
                issue = pd.Timestamp(issue_text)
                target = pd.Timestamp(target_text)
                split_start = pd.Timestamp(SPLITS[split_name][0], tz="UTC")
                split_end = pd.Timestamp(SPLITS[split_name][1], tz="UTC")
                self.assertGreaterEqual(issue, split_start)
                self.assertLessEqual(target, split_end)

        names = list(SPLITS)
        for i, left in enumerate(names):
            for right in names[i + 1:]:
                self.assertTrue(pair_sets[left].isdisjoint(pair_sets[right]))
        boundary = self.report["boundary_audit"]
        self.assertTrue(boundary["issue_target_pairs_do_not_overlap"])
        self.assertTrue(boundary["eligible_issue_times_do_not_overlap"])
        self.assertTrue(boundary["eligible_target_times_do_not_overlap"])

    def test_missing_input_is_kept_but_missing_target_is_excluded(self):
        split = self.report["splits"]["validation"]
        self.assertIn("missing_values_inside_eligible_windows", split)
        self.assertGreaterEqual(split["missing_values_inside_eligible_windows"], 0)
        self.assertEqual(split["excluded_window_missing_values"], 0)
        self.assertEqual(split["excluded_issue_missing"], 1)
        rows = pd.read_csv(self.output_dir / "validation_issue_times.csv")
        self.assertNotIn("2022-01-02T08:00:00+00:00", rows["issue_time"].tolist())


if __name__ == "__main__":
    unittest.main()
