# Weather Prediction

## Research question

Can a weather-trained recurrent neural-network architecture improve 24-hour-ahead
temperature forecasts over same-hour-yesterday persistence and simple
weather-trained statistical baselines for one station?

This repository currently evaluates DWD station `00433`
([Berlin-Tempelhof](https://www.dwd.de/)).

## Data

The raw authoritative inputs are:

- [Hourly air-temperature archive](https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/air_temperature/historical/stundenwerte_TU_00433_19510101_20251231_hist.zip)
- [Hourly moisture archive](https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/moisture/historical/stundenwerte_TF_00433_19490101_20251231_hist.zip)

Raw archives, station descriptions, checksums, the audit, and retrieval
instructions are under [`data/`](/Applications/study/Weather_Prediction/data).
The scoped merge is
[`data/weather_hourly_00433_2000-01-01_2025-12-31.csv`](/Applications/study/Weather_Prediction/data/weather_hourly_00433_2000-01-01_2025-12-31.csv).

The experiment uses:

- Issue time `t`: one exact UTC hourly observation
- Target time: `t + 24 elapsed hours`
- Input history: 168 hourly temperature observations ending at `t`
- Initial features: temperature and calendar features only
- Provisional splits: training 2000-2021, validation 2022-2023, test 2024-2025
- Primary metric: mean absolute error (MAE), in degrees Celsius

See [`EXPERIMENT_SPEC.md`](/Applications/study/Weather_Prediction/EXPERIMENT_SPEC.md)
for the full forecast contract and leakage policy.

## Reproduce the data audit

```bash
cd /Applications/study/Weather_Prediction
python3 src/data_acquire.py
```

The command downloads the raw ZIP files and station descriptions, parses both
products, and regenerates the merged CSV and audits.

To reuse files already in `data/raw/`:

```bash
python3 src/data_acquire.py --skip-download
```

Verify raw archives:

```bash
cd data/raw
sha256sum -c SHA256SUMS.txt
```

## Run the experiment

Install the pinned environment and reproduce the dataset examples, focused
tests, model selection, final evaluation, metrics, and plot:

```bash
cd /Applications/study/Weather_Prediction
python3 -m pip install -r requirements.txt
python3 src/build_forecast_dataset.py
PYTHONPATH=src python3 -m unittest -v src/test_forecast_dataset.py src/test_run_experiment.py
python3 src/run_experiment.py
```

`src/run_experiment.py` writes the frozen train/validation configuration
before test scoring, then saves common-time forecasts, metrics, paired
block-bootstrap intervals, seasonal/hour breakdowns, and a plot under
`results/`. Re-run `python3 src/data_acquire.py --skip-download` first if the
hourly merged CSV needs to be regenerated from the local raw archives.

See [`THESIS_REPORT.md`](THESIS_REPORT.md) for final evidence and
interpretation, [`PROJECT_NOTES.md`](PROJECT_NOTES.md) for the phase history,
and [`EXPERIMENT_SPEC.md`](EXPERIMENT_SPEC.md) for the forecast contract.