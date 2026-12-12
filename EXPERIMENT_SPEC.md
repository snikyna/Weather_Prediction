# Experiment: 24-hour temperature prediction

## Question and decision

For one Berlin location, does a weather-trained LSTM using the previous seven
days of hourly temperatures and calendar features reduce 24-hour-ahead
temperature MAE versus same-hour-yesterday persistence? This is a hypothesis,
not an established result. Evidence in its favor requires a lower MAE on the
same chronological test cases, with leakage-safe inputs and reproducible,
dependence-aware uncertainty. The final held-out result supports the
hypothesis for the selected station and time period; see `THESIS_REPORT.md`.

## Data and forecast contract

- Selected location: DWD Berlin-Tempelhof, station **00433**. Selection was
  based on authoritative hourly archive availability, station metadata, and
  coverage through 2025; acquisition and audit evidence is recorded under
  `data/`.
- Normalize observations to an hourly **UTC** timeline. Handle duplicate,
  missing, and quality-flagged observations under a documented policy before
  building examples; settle that policy from the chosen source before tuning.
- An issue time `t` is an exact UTC hour with observed temperature. The target
  is the observed temperature at `t + 24 hours` (24 elapsed hours, not
  necessarily the same local clock hour across daylight-saving changes).
- The input temperature window is the 168 hourly observations from `t - 167h`
  through `t`, inclusive. Never use weather observations after `t`.
- Initial features are temperature plus calendar features only. Calendar
  values may describe input timestamps and the known target timestamp (for
  example hour and   day of year); they must be derivable from timestamps, not future weather.
  The implemented cyclical encoding maps non-leap dates to a canonical
  365-day year and places February 29 between February 28 and March 1.

## Splits and leakage controls

Use contiguous chronological train, validation, and test periods, assigned by
forecast issue time. An example is eligible for a period only when both its
issue time and target time fall within that period, so no training target
crosses into validation or test. The cutoffs were fixed before modeling:
training 2000–2021, validation 2022–2023, and test 2024–2025. The station
coverage audit and final eligible counts are recorded in
`data/forecast_examples/dataset_audit.json` and the frozen model configuration.

Fit preprocessing, climatology, and model parameters on training data only;
use validation only for model/setting selection. Freeze the chosen pipeline,
feature policy, and analysis before opening test results. Keep test targets
out of fitting and tuning. At a test issue time, earlier observations—including
observations in a preceding split—may be inputs only if they would genuinely
have been available by that time. Keep every forecast's input window causal.

## Comparators and candidate

Evaluate every method on the same eligible issue times and target observations:

1. **Persistence:** predict `T(t + 24h) = T(t)` (same-hour-yesterday).
2. **Seasonal climatology:** training-only mean temperature by UTC hour ×
   canonical day-of-year; February 29 is a distinct key, with hour-specific
   circular ±15-day smoothing when a cell is absent.
3. **Ridge:** linear regression with L2 regularization on the 168-hour
   temperature history and calendar features; the implemented lags are 0, 1,
   3, 6, 12, 24, 48, 72, and 167 hours before issue. Alpha is chosen from
   `{0.1, 1, 10, 100}` by validation MAE.
4. **LSTM candidate:** from-scratch one-layer, 32-unit LSTM with a linear
   output head, trained with MSE loss. Training and validation use a fixed
   six-hour subsample; epoch is chosen from at most 12 using validation MAE.

There is no stock model implementation in this repository. The LSTM's
provenance is therefore **from scratch** (architecture adaptation), not reuse
of existing code. Reuse an implementation if one becomes available, but record
its source and changes; do not imply stock code exists here.

## Evaluation and uncertainty

- Primary metric: test **MAE** in the source temperature units.
- Also report **RMSE** and mean signed error (bias; prediction minus observed).
- For each comparator, including the LSTM, report paired per-issue-time
  differences versus persistence:
  `Δ = |prediction_comparator - observation| - |prediction_persistence - observation|`.
  A negative mean favors that comparator.
- Quantify uncertainty with a reproducible paired block bootstrap over
  chronological issue times, resampling identical time blocks for each method.
  Record the random seed, replicate count, block length, and confidence
  interval procedure. Block length is chosen using validation persistence
  error dependence only, before test scoring; the selected length is 48 hours.
- Report results by meteorological season and UTC hour, with sample counts.
  Treat these breakdowns as diagnostic, and disclose small or incomplete groups.
- Report eligible-case counts, missing-data exclusions, split cutoffs, and all
  preprocessing and tuning choices alongside metrics.

## Reproducibility and scope

Run commands and dependency versions are recorded in `README.md`,
`PROJECT_NOTES.md`, and the frozen run outputs. `src/run_experiment.py` writes
the selected preprocessing and model configuration before scoring the
test targets.

## Station and split selection

- Selected station: DWD Berlin-Tempelhof, station **00433**.
- Temperature and humidity were acquired from the authoritative DWD hourly
  historical archives listed in `data/README.md`; raw SHA-256 checksums and
  the machine-readable coverage audit are in `data/raw/SHA256SUMS.txt` and
  `data/audit.json`.
- Chronological issue-time splits selected before modeling:
  - train: 2000-2021,
  - validation: 2022-2023,
  - test: 2024-2025.
- The coverage and eligible-count audit passed. Both issue and target are
  observed for each eligible case; missing values elsewhere in the causal
  history are retained and imputed only by the documented training-fitted
  procedure.

## Final evaluation

The test has 17,510 common issue times across all four methods. The LSTM test
MAE was 2.282°C versus 2.484°C for persistence and 2.328°C for Ridge. Paired
48-hour block-bootstrap intervals favor the LSTM against both references.
Full metrics, uncertainty, seasonal/hour diagnostics, and limits are in
`THESIS_REPORT.md` and `results/metrics.json`.
