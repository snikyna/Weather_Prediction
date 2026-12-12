# DWD station 00433 raw data

Station: **Berlin-Tempelhof (00433)**.

## Exact acquisition URLs

- Temperature archive:
  https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/air_temperature/historical/stundenwerte_TU_00433_19510101_20251231_hist.zip
- Temperature station-description file:
  https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/air_temperature/historical/TU_Stundenwerte_Beschreibung_Stationen.txt
- Moisture/humidity archive:
  https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/moisture/historical/stundenwerte_TF_00433_19490101_20251231_hist.zip
- Moisture/humidity station-description file:
  https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/moisture/historical/TF_Stundenwerte_Beschreibung_Stationen.txt

Raw archives and downloaded station descriptions are stored under `data/raw/`.
All raw files except `SHA256SUMS.txt` are checksummed in that file.

The archive contents provide station geography, parameter descriptions, units,
source equipment periods, and temperature missing-data metadata. The audit
records all of these without inventing quality-code semantics.

## Reproduce

```sh
python3 src/data_acquire.py
```

To process existing downloaded files without network access:

```sh
python3 src/data_acquire.py --skip-download
```

The generated machine-readable result is `data/audit.json`; the human-readable
summary is `data/audit.md`. The scoped, merged hourly table is
`data/weather_hourly_00433_2000-01-01_2025-12-31.csv`.
