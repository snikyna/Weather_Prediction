import shutil
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from run_experiment import (
    climatology_fit,
    climatology_predict,
    fit_ridge,
    mae,
    metric_summary,
    observed_target,
    persistence_predict,
    ridge_features,
    validate_common_test_samples,
)


class ForecastExperimentTests(unittest.TestCase):
    def setUp(self):
        self.test_dir = Path("src/.test_run_experiment")
        self.test_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_persistence_and_exact_elapsed_24_hour_target(self):
        index = pd.date_range("2024-01-01", periods=400, freq="h", tz="UTC")
        temperature = pd.Series(np.arange(len(index), dtype=float), index=index)
        issue = index[200]
        self.assertEqual(persistence_predict(temperature, pd.DatetimeIndex([issue]))[0], 200.0)
        self.assertEqual(observed_target(temperature, issue), 224.0)
        self.assertEqual(
            issue + pd.Timedelta(hours=24) - issue,
            pd.Timedelta(hours=24),
        )

    def test_climatology_uses_training_hour_and_canonical_calendar_day(self):
        index = pd.date_range("2001-01-01", "2002-12-31 23:00", freq="h", tz="UTC")
        temperature = pd.Series(0.0, index=index)
        train_issue = pd.Timestamp("2001-01-31 00:00", tz="UTC")
        test_issue = pd.Timestamp("2002-01-31 00:00", tz="UTC")
        temperature.loc[train_issue + pd.Timedelta(hours=24)] = 8.25
        temperature.loc[test_issue + pd.Timedelta(hours=24)] = 99.0
        model = climatology_fit(temperature, pd.DatetimeIndex([train_issue]))
        estimate = climatology_predict(model, pd.DatetimeIndex([test_issue]))
        self.assertEqual(estimate[0], 8.25)

    def test_ridge_features_are_exactly_causal_lag_values(self):
        index = pd.date_range("2024-01-01", periods=400, freq="h", tz="UTC")
        temperature = pd.Series(np.arange(len(index), dtype=float), index=index)
        issue = index[200]
        features = ridge_features(temperature, pd.DatetimeIndex([issue]), median=0.0)
        self.assertEqual(features[0, 0], 200.0)
        self.assertEqual(features[0, 1], 199.0)
        self.assertEqual(features[0, 2], 197.0)
        self.assertEqual(features[0, 8], 33.0)
        altered_future = temperature.copy()
        altered_future.loc[issue + pd.Timedelta(hours=1):] = -999.0
        future_independent = ridge_features(
            altered_future, pd.DatetimeIndex([issue]), median=0.0
        )
        np.testing.assert_array_equal(features, future_independent)

    def test_ridge_alpha_and_scaler_are_selected_from_train_validation_only(self):
        train_x = np.asarray([[0.0], [1.0], [2.0], [3.0]])
        train_y = np.asarray([0.0, 1.0, 2.0, 3.0])
        validation_x = np.asarray([[4.0], [5.0]])
        validation_y = np.asarray([4.0, 5.0])
        scaler, model, alpha, validation_maes = fit_ridge(
            train_x, train_y, validation_x, validation_y
        )
        np.testing.assert_array_equal(scaler.mean_, np.asarray([1.5]))
        self.assertIn(alpha, validation_maes)
        self.assertAlmostEqual(validation_maes[alpha], mae(validation_y, model.predict(
            scaler.transform(validation_x)
        )))
        self.assertEqual(alpha, min(validation_maes, key=validation_maes.get))

    def test_metrics_and_common_sample_guard(self):
        issues = pd.date_range("2024-01-01", periods=2, freq="h", tz="UTC")
        targets = np.asarray([1.0, 3.0])
        predictions = {
            "persistence": np.asarray([0.0, 5.0]),
            "lstm": np.asarray([2.0, 2.0]),
        }
        validate_common_test_samples(issues, targets, predictions)
        self.assertEqual(metric_summary(targets, predictions["lstm"]), {
            "mae_c": 1.0, "rmse_c": 1.0, "bias_c": 0.0,
        })
        with self.assertRaises(ValueError):
            validate_common_test_samples(
                issues, targets, {"persistence": predictions["persistence"], "lstm": np.asarray([1.0])}
            )


if __name__ == "__main__":
    unittest.main()
