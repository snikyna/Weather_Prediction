# Project notes

## Phase 1 — experiment definition

- Repository inspection found only `README.md` containing the project title.
  No model/code, dependency manifests, data, or run instructions are present.
- Defined the proposed Berlin single-location, UTC-hourly, 24-hour-ahead
  temperature experiment in `EXPERIMENT_SPEC.md`.
- Station choice and split cutoffs remain pending data-source availability and
  coverage; the cutoffs must be recorded before tuning. No data was acquired
  and no code or model was implemented.

## Phase 2 — station acquisition and coverage audit

- Selected Berlin-Tempelhof station **00433** as the candidate, not yet as an
  established suitable station.
- Acquired the exact DWD historical hourly temperature and moisture archives
  under `data/raw/`, plus station-description files and SHA-256 checksums.
- Built a reproducible parser/audit in `src/data_acquire.py`.
- The hypothesis splits are 2000-2021 training, 2022-2023 validation, and
  2024-2025 test. They remain provisional until `data/audit.json` demonstrates
  continuous enough coverage and usable metadata/quality evidence.
- No model, baseline, preprocessing fit, or test evaluation was implemented.

## Phase 3 — forecast dataset construction

- Built UTC leakage-safe forecast examples with a `t -> t + 24h` target and
  a 168-hour causal input window from `t - 167h` through `t`, inclusive.
- Assignments are by issue time, and each eligible example requires both issue
  and target timestamps to fall in the same split.  A target that is missing
  excludes the example; missing input temperatures remain in the timeline,
  are retained in eligible windows, and are counted but never imputed by the
  builder.
- Imputation is deferred.  The planned procedure is window-local linear
  interpolation within causal 168-hour windows, followed only if needed by a
  median fitted exclusively from observed training-split temperatures.
- Per-split issue/target CSVs and `data/forecast_examples/dataset_audit.json`
  report the result.  No baselines or modeling are implemented.
- Counts:
  - Train (2000-2021): **192344 eligible examples**, 329 missing targets,
    24 targets outside the split, 47726 missing input values in eligible
    windows, and 167 windows shorter than 168 at the timeline start.
  - Validation (2022-2023): **17365 eligible examples**, 131 missing targets,
    24 targets outside the split, and 19382 missing input values in eligible
    windows.
  - Test (2024-2025): **17515 eligible examples**, 5 missing targets,
    24 targets outside the split, and 840 missing input values in eligible
    windows.
- Split audit: no eligible issue-time, target-time, or issue/target-pair
  overlap across train, validation, and test.
- Reproduce with:

```sh
PYTHONPATH=src python3 -m unittest -v src/test_forecast_dataset.py
python3 src/build_forecast_dataset.py
```
