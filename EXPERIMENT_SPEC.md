# Phase 1 experiment: 24-hour temperature prediction

## Question and decision

For one Berlin location, does a weather-trained LSTM using the previous seven
days of hourly temperatures and calendar features reduce 24-hour-ahead
temperature MAE versus same-hour-yesterday persistence? This is a hypothesis,
not an established result. Evidence in its favor requires a lower MAE on the
same chronological test cases, with leakage-safe inputs and reproducible,
dependence-aware uncertainty. No improvement or worse MAE weakens the thesis.

## Data and forecast contract

- Use one location in Berlin. The station is **not selected**: choose it only
  after checking source availability, coverage, and metadata; record its
  identifier and selection rationale before modeling. Do not assume a station.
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
  example hour and day of year); they must be derivable from timestamps, not
  future weather. Document encoding, including leap-day handling, before
  tuning. Do not add other weather variables in Phase 1.

## Splits and leakage controls

Use contiguous chronological train, validation, and test periods, assigned by
forecast issue time. An example is eligible for a period only when both its
issue time and target time fall within that period, so no training target
crosses into validation or test. Record issue- and target-time ranges for each
period. Exact UTC cutoffs depend on the selected station's usable coverage
and are **TBD** until that coverage is inspected. Before any model or
hyperparameter tuning, choose and record all cutoff timestamps, the rationale,
and the resulting example counts in the experiment record. Do not choose
cutoffs based on test results.

Fit preprocessing, climatology, and model parameters on training data only;
use validation only for model/setting selection. Freeze the chosen pipeline,
feature policy, and analysis before opening test results. Keep test targets
out of fitting and tuning. At a test issue time, earlier observations—including
observations in a preceding split—may be inputs only if they would genuinely
have been available by that time. Keep every forecast's input window causal.

## Comparators and candidate

Evaluate every method on the same eligible issue times and target observations:

1. **Persistence:** predict `T(t + 24h) = T(t)` (same-hour-yesterday).
2. **Seasonal climatology:** training-only mean temperature by hour-of-day ×
   day-of-year; document smoothing and leap-day handling before evaluation.
3. **Ridge:** linear regression with L2 regularization on the 168-hour
   temperature history and the allowed calendar features; select regularization
   on validation only.
4. **LSTM candidate:** adapt the proposed stock architecture as a small 1–2
   layer LSTM with a linear output head, trained with MSE loss. Select any
   architecture and training settings using training/validation only.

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
  interval procedure. Choose/document block length using validation-period
  dependence only, before test evaluation; report the test paired-MAE
  difference and interval.
- Report results by meteorological season and UTC hour, with sample counts.
  Treat these breakdowns as diagnostic, and disclose small or incomplete groups.
- Report eligible-case counts, missing-data exclusions, split cutoffs, and all
  preprocessing and tuning choices alongside metrics.

## Reproducibility and scope

Run commands: **TBD** (no pipeline or run instructions exist yet). Record the
eventual commands, environment/dependency versions, data source and retrieval
metadata, station identifier, and random seeds with results. Phase 1 defines
the experiment only: it does not acquire data, implement a pipeline/model, or
claim a result.

Acceptance requires exact `t → t+24h` target semantics; causal 168-hour inputs
and known-calendar-only features; one Berlin location with station selection
pending actual availability; chronological, documented pre-tuning cutoffs and
an untouched final test; the stated baselines, candidate, metrics, and
dependence-aware paired uncertainty; and no implementation or data-acquisition
scope creep.

## Phase 2 station and split hypothesis

- Candidate station: DWD Berlin-Tempelhof, station **00433**.
- Temperature and humidity were acquired from the authoritative DWD hourly
  historical archives listed in `data/README.md`; raw SHA-256 checksums and
  the machine-readable coverage audit are in `data/raw/SHA256SUMS.txt` and
  `data/audit.json`.
- Candidate chronological splits, for issue-time eligibility after the audit:
  - train: 2000-2021,
  - validation: 2022-2023,
  - test: 2024-2025.
- These splits remain a **hypothesis**, not a finalized selection. Exact
  station suitability, retained period coverage, and split cutoffs require
  passing the DWD coverage audit before modeling or baseline implementation.
