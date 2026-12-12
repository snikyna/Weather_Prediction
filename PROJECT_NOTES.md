# Project notes

## Phases 1–3 — definition, data, and forecast examples

- The experiment uses DWD Berlin-Tempelhof station **00433**, selected after
  checking the official station metadata and hourly archive coverage.
- Raw DWD inputs, source URLs, checksums, and acquisition/audit details are
  documented under `data/`.
- The forecast contract is UTC hourly issue time `t`, exact target `t + 24h`,
  and a causal 168-hour input window ending at `t`.
- Final chronological issue-time splits were fixed before modeling:
  train 2000–2021, validation 2022–2023, and test 2024–2025. Both issue and
  target must belong to the same period.
- An eligible issue requires observed temperature at both issue and target.
  Missing values elsewhere in the history are retained and imputed within the
  causal window only; the fallback median is fit from training targets only.
- Current dataset audit counts:
  - Train: **192,175** examples; 329 missing issue observations, 169 missing
    targets, 24 targets beyond the split, 167 initial windows out of bounds;
    41,192 missing values inside retained histories.
  - Validation: **17,312** examples; 131 missing issue observations, 53
    missing targets, 24 targets beyond the split; 16,937 missing values inside
    retained histories.
  - Test: **17,510** examples; 5 missing issue observations, 5 missing targets,
    24 targets beyond the split; 829 missing values inside retained histories.
- The test issues in `data/forecast_examples/test_issue_times.csv` have no
  overlap with the other split's issue/target pairs. The builder checks the
  exact 24-hour offset, full hourly window, and split boundaries.

## Phases 4–6 — modeling, final evaluation, and thesis evidence

- Implemented in `src/run_experiment.py`: persistence, training-only
  hour-of-day × canonical day-of-year climatology, standardized Ridge, and a
  from-scratch one-layer, 32-unit LSTM.
- Ridge alpha (grid 0.1, 1, 10, 100) and LSTM epoch (maximum 12) are selected
  using validation only. The strongest comparator is selected among
  persistence, climatology, and Ridge on the same six-hour validation sample
  used for LSTM epoch selection.
- Model and preprocessing decisions are written to
  `results/frozen_configuration.json` **before** test targets are scored.
  Test inputs remain causal; test target values are used only for final
  evaluation. All four models produce predictions on the same test timestamps.
- The final test has **17,510** common forecasts. Test MAE / RMSE / bias (°C):
  persistence **2.484 / 3.231 / +0.009**; climatology **3.277 / 4.177 /
  −1.086**; Ridge **2.328 / 2.965 / −0.241**; LSTM **2.282 / 2.908 /
  −0.114**.
- Paired 48-hour moving-block bootstrap (2,000 replicates, seed 2026):
  LSTM − persistence MAE **−0.202°C** (95% CI **[−0.259, −0.143]**);
  LSTM − validation-selected Ridge **−0.047°C** (95% CI
  **[−0.069, −0.023]**). Both intervals favor the LSTM.
- Every season has at least 4,320 cases and every UTC-hour group at least 726;
  full MAE/RMSE/bias breakdowns are in `results/metrics.json`.
- `THESIS_REPORT.md` records the interpretation, choices, uncertainty, and
  limitations. `results/forecast_results.csv`, `results/results_table.csv`,
  and `results/forecast_vs_observed.png` contain the case-level evidence,
  summary table, and plot.
- An independent code-review pass found no significant leakage or
  reproducibility issues.

## Reproduction

```sh
python3 -m pip install -r requirements.txt
python3 src/data_acquire.py --skip-download
python3 src/build_forecast_dataset.py
PYTHONPATH=src python3 -m unittest -v src/test_forecast_dataset.py src/test_run_experiment.py
python3 src/run_experiment.py
```

The full run records Python and dependency versions, the input data hash,
split/count metadata, seeds, and validation-selected settings in
`results/frozen_configuration.json` and `results/metrics.json`.
