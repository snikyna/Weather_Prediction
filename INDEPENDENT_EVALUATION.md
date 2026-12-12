# Independent Held-Out Evaluation

## Verdict

The hypothesis is supported for DWD Berlin-Tempelhof station `00433` over the
2024–2025 held-out test period. The from-scratch LSTM has lower MAE than
persistence, seasonal climatology, and Ridge on exactly matched forecast
timestamps. This is evidence for this station and period only.

## Matching and scoring

The independent join used:

- Saved predictions: [`results/forecast_results.csv`](/Applications/study/Weather_Prediction/results/forecast_results.csv)
- Raw DWD observations: [`data/weather_hourly_00433_2000-01-01_2025-12-31.csv`](/Applications/study/Weather_Prediction/data/weather_hourly_00433_2000-01-01_2025-12-31.csv)
- Reproduction code: [`src/recalculate_heldout_scores.py`](/Applications/study/Weather_Prediction/src/recalculate_heldout_scores.py)

Each retained row has issue time `t`, target time `t + 24h`, and a target
temperature observed in the raw DWD table. The 17,510 common issue-target pairs
were required to have an observed issue and target temperature. Five missing
issue temperatures, five missing target temperatures, and 24 targets outside
the test split were excluded.

## Recalculated metrics

| Model | MAE (°C) | RMSE (°C) | Mean signed error (°C) |
|---|---:|---:|---:|
| Persistence | 2.483912 | 3.230623 | +0.009326 |
| Seasonal climatology | 3.277435 | 4.177234 | -1.086480 |
| Ridge | 2.328281 | 2.965260 | -0.240789 |
| **LSTM** | **2.281656** | **2.907503** | **-0.113825** |

Ridge is the strongest baseline. The LSTM is **0.046626 °C lower in MAE**
than Ridge, a **2.003% relative reduction**.

## Test-week chart

![Held-out test week: observed versus LSTM](/Applications/study/Weather_Prediction/results/heldout_test_week_observed_vs_lstm.png)

## Leakage and reproducibility

The frozen configuration and runner confine fitting and tuning to training
2000–2021 and validation 2022–2023. Test targets were used only after settings
were frozen. The raw-data hash and test-issue hash match the frozen
configuration. The independent metric rerun agrees exactly with the saved
aggregates.

A saved LSTM checkpoint is absent. Therefore, the exact trained model and
training trajectory cannot be reconstructed from this workspace, although all
saved predictions can be independently joined and scored against raw DWD
observations. The no-missing-checkpoint limitation prevents independent replay
of model training.

## Limitations

- Evidence is limited to one station, hourly 24-hour horizon, and 2024–2025.
- The comparison is paired on 17,510 timestamps but has no independent station
  or future-year replication.
- Quality-code meanings are not documented in the supplied DWD metadata.
- Missing issue/target temperatures were excluded using observed-target rules;
  missing history values were handled in the preprocessing pipeline.
- The test chart is one illustrative week and is not a separate result.

Reproduce the independent scores:

```sh
python3 src/recalculate_heldout_scores.py
```
