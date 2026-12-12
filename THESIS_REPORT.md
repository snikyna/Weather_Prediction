# Thesis experiment report: 24-hour temperature forecasts

## Result in brief

On the predeclared 2024–2025 Berlin-Tempelhof test period, the selected
from-scratch LSTM had the lowest MAE of the four methods and improved on both
same-hour-yesterday persistence and the validation-selected strongest
baseline, Ridge. Paired 95% block-bootstrap intervals exclude zero in favor of
the LSTM for both comparisons. This supports the working hypothesis for this
station and period; it does not establish generalization to other stations or
future climate regimes.

## Data, forecast, and split protocol

- **Location/source:** DWD Berlin-Tempelhof, station `00433`; hourly DWD
  observations described in `data/README.md` and audited in `data/audit.json`.
- **Forecast contract:** exact UTC issue hour `t`; target is `t + 24 elapsed
  hours`; predictors use the 168 hourly temperatures from `t − 167h` through
  `t`, inclusive. Issue and target observations must both be present.
- **Splits fixed before tuning:** train 2000–2021, validation 2022–2023, and
  final test 2024–2025, assigned by issue time. Each example's target remains
  inside its issue-time split. Inputs at test time may include earlier
  observations from the preceding periods because these would be available
  operationally.
- **Eligible examples:** train 192,175; validation 17,312; test 17,510. The
  test period excluded 5 issue observations that were missing, 5 missing
  targets, and 24 targets beyond the split boundary. No test cases were
  subsequently dropped for a model; every method uses the same 17,510 issue
  times and targets.
- **Missing history:** linear interpolation is performed only inside each
  issue's causal history window. Remaining values use the median of observed
  training targets. The fallback, Ridge feature scaler, LSTM target mean and
  scale, climatology, and all model parameters are fit without test targets.
- **Calendar handling:** seasonal features use UTC issue-time hour and a
  canonical 365-day year; February 29 is a distinct climatology key and maps
  between February 28 and March 1 for cyclical features. Missing climatology
  cells use an hour-specific ±15-day circular neighborhood, falling back to
  the training mean only when needed.

## Models and validation-only selection

1. **Persistence:** prediction is the observed temperature at issue time.
2. **Climatology:** training-target mean by UTC hour and canonical day of year.
3. **Ridge:** standardized temperature values at lags 0, 1, 3, 6, 12, 24, 48,
   72, and 167 hours plus cyclic UTC hour/day features. The scaler is fit on
   training rows. Alpha is selected from `{0.1, 1, 10, 100}` by full-validation
   MAE; selected alpha is **100** (validation MAE **2.2761°C**).
4. **LSTM:** from-scratch one-layer, 32-unit LSTM with linear output, MSE loss,
   Adam (`lr=0.002`), batch size 128, and up to 12 epochs. Training uses a
   deterministic six-hour subsample (32,029 train / 2,885 validation
   sequences); validation MAE selects epoch **12** (**2.2244°C**). No test
   score informed this selection.

The strongest baseline was selected before test scoring from persistence,
climatology, and Ridge on the same six-hour validation issue sample used for
LSTM epoch selection. Ridge was strongest (validation MAE **2.2719°C**;
persistence **2.4329°C**; climatology **3.2914°C**). All preprocessing,
selection results, split counts, seeds, and the input data SHA-256 are saved
in `results/frozen_configuration.json`, which the runner writes before
extracting test targets for scoring.

## Final test metrics

All values are in °C; bias is prediction minus observation. Lower MAE/RMSE is
better; bias near zero indicates little average signed error.

| Model | MAE | RMSE | Bias |
|---|---:|---:|---:|
| Persistence | 2.4839 | 3.2306 | +0.0093 |
| Climatology | 3.2774 | 4.1772 | −1.0865 |
| Ridge | 2.3283 | 2.9653 | −0.2408 |
| **LSTM** | **2.2817** | **2.9075** | **−0.1138** |

### Paired MAE evidence

Differences are candidate absolute error minus reference absolute error, so
negative values favor the LSTM.

| Paired comparison | MAE difference | 95% block-bootstrap CI |
|---|---:|---:|
| LSTM − persistence | −0.2023°C | [−0.2586, −0.1426] |
| LSTM − validation-selected Ridge | −0.0466°C | [−0.0692, −0.0231] |

Intervals use 2,000 paired moving-block bootstrap replicates, percentile
limits, seed `2026`, and **48-hour** blocks. Block length was selected using
validation-period persistence absolute-error autocorrelation only (first
three consecutive hourly autocorrelations below 0.10, rounded up to a
24-hour multiple; 24–336-hour bounds). Each replicate uses the same sampled
chronological blocks for every comparison. The method is reproducible and
accounts for short-range temporal dependence; it does not eliminate
uncertainty about longer-range or cross-year variation.

## Diagnostic breakdowns

Values below are MAE in °C. All seasonal and hourly groups have substantial
support: at least 4,320 cases per season and 726 per UTC hour. These are
diagnostic summaries, not separately powered hypotheses.

| Season | n | Persistence | Climatology | Ridge | LSTM |
|---|---:|---:|---:|---:|---:|
| Autumn | 4,368 | 2.153 | 2.859 | 2.029 | 2.014 |
| Spring | 4,408 | 2.580 | 3.699 | 2.488 | 2.433 |
| Summer | 4,414 | 2.780 | 2.871 | 2.518 | 2.415 |
| Winter | 4,320 | 2.418 | 3.685 | 2.274 | 2.261 |

| UTC hour | n | Persistence | Climatology | Ridge | LSTM |
|---|---:|---:|---:|---:|---:|
| 00 | 730 | 2.480 | 3.096 | 2.314 | 2.244 |
| 01 | 730 | 2.541 | 3.135 | 2.372 | 2.295 |
| 02 | 730 | 2.530 | 3.104 | 2.342 | 2.283 |
| 03 | 730 | 2.513 | 3.047 | 2.337 | 2.275 |
| 04 | 730 | 2.477 | 3.070 | 2.298 | 2.261 |
| 05 | 730 | 2.363 | 3.051 | 2.187 | 2.176 |
| 06 | 730 | 2.268 | 3.049 | 2.114 | 2.093 |
| 07 | 728 | 2.261 | 3.100 | 2.106 | 2.087 |
| 08 | 728 | 2.299 | 3.156 | 2.153 | 2.127 |
| 09 | 726 | 2.385 | 3.248 | 2.256 | 2.211 |
| 10 | 728 | 2.482 | 3.305 | 2.337 | 2.299 |
| 11 | 730 | 2.551 | 3.457 | 2.414 | 2.352 |
| 12 | 730 | 2.721 | 3.629 | 2.570 | 2.504 |
| 13 | 730 | 2.668 | 3.696 | 2.522 | 2.470 |
| 14 | 730 | 2.695 | 3.685 | 2.546 | 2.483 |
| 15 | 730 | 2.597 | 3.597 | 2.480 | 2.432 |
| 16 | 730 | 2.580 | 3.583 | 2.460 | 2.421 |
| 17 | 730 | 2.492 | 3.479 | 2.364 | 2.336 |
| 18 | 730 | 2.450 | 3.344 | 2.310 | 2.288 |
| 19 | 730 | 2.408 | 3.236 | 2.261 | 2.220 |
| 20 | 730 | 2.447 | 3.176 | 2.272 | 2.214 |
| 21 | 730 | 2.455 | 3.152 | 2.262 | 2.206 |
| 22 | 730 | 2.468 | 3.141 | 2.293 | 2.231 |
| 23 | 730 | 2.480 | 3.121 | 2.307 | 2.251 |

## Interpretation, limits, and artifacts

The LSTM improves test MAE by about **8.1% versus persistence** and **2.0%
versus Ridge**. Both paired intervals are strictly negative, so the prespecified
test criterion is met on this dataset. Ridge is a strong comparator and the
LSTM advantage over it is small in absolute temperature units. Results are
limited to one DWD station and a two-year test period; further stations,
rolling-origin periods, operational uncertainty, and model robustness tests
are needed before claiming broad superiority.

- Frozen settings and input hash: `results/frozen_configuration.json`
- Per-model metrics, bootstrap intervals, and full subgroup tables:
  `results/metrics.json`
- Every prediction/target/issue-time row: `results/forecast_results.csv`
- Compact metric table: `results/results_table.csv`
- Observed-versus-predicted plot: `results/forecast_vs_observed.png`
- Independent code-review pass: no significant findings on leakage or
  reproducibility.
- Reproducibility check: two consecutive full runs produced identical SHA-256
  hashes for the metrics, per-case predictions, summary table, and frozen
  configuration.

Reproduce with:

```sh
python3 -m pip install -r requirements.txt
python3 src/build_forecast_dataset.py
PYTHONPATH=src python3 -m unittest -v src/test_forecast_dataset.py src/test_run_experiment.py
python3 src/run_experiment.py
```
