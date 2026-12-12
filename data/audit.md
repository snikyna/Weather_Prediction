# Station 00433 Data Acquisition and Coverage Audit

## Scope and conclusion

- Station: **00433 — Berlin-Tempelhof**
- Audit scope: **2000-01-01 00:00 UTC through 2025-12-31 23:59 UTC**
- Thesis status: **hypothesis only; pass/fail is based on the coverage evidence below**
- Coverage finding: merged products cover 99.692% of expected UTC hours with no duplicate timestamps.
- Quality finding: units and quality columns are identified, but code-value meanings are not documented in the downloaded archive metadata; quality rows are therefore reported, not interpreted.
- Decision posture: coverage supports continued hypothesis evaluation; quality usability remains undocumented, so the station is not yet asserted suitable.

## Timestamp semantics

- DWD temperature parameter metadata says hours were MEZ before 1995-01-31, UTC from 1995-02-01, and UTC from 2001-04-01 onward.
- DWD moisture parameter metadata says its hourly records are UTC for the 2000–2025 scope.
- For this audit, all scoped `MESS_DATUM` values are treated as UTC because both product metadata and the scope after 1995 support UTC. No timestamps were shifted; this records the source metadata assumption.

## Sources

- Temperature archive: `https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/air_temperature/historical/stundenwerte_TU_00433_19510101_20251231_hist.zip`
- Humidity archive: `https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/moisture/historical/stundenwerte_TF_00433_19490101_20251231_hist.zip`
- Temperature station list: `https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/air_temperature/historical/TU_Stundenwerte_Beschreibung_Stationen.txt`
- Humidity station list: `https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/moisture/historical/TF_Stundenwerte_Beschreibung_Stationen.txt`

## Station metadata

- External station description: ID `00433`, name `Berlin-Tempelhof`, elevation `48.0 m`, coordinates `52.4676, 13.402`
- Zip geography periods:
  - 19180401 to 19351231: elevation 47.0 m, coordinates 52.4641, 13.4003
  - 19360101 to 19470630: elevation 48.0 m, coordinates 52.4776, 13.4035
  - 19470701 to 19510228: elevation 48.2 m, coordinates 52.4811, 13.3872
  - 19510301 to 19570430: elevation 48.0 m, coordinates 52.483, 13.3914
  - 19570501 to 19700909: elevation 51.0 m, coordinates 52.4719, 13.4191
  - 19700910 to 20220912: elevation 47.72 m, coordinates 52.4675, 13.4021
  - 20220913 to 20250922: elevation 47.74 m, coordinates 52.4676, 13.402
  - 20250923 to open: elevation 47.74 m, coordinates 52.4676, 13.402

## Units and columns

- Temperature: `TT_TU`, degrees Celsius (`°C`) in the TU product metadata; quality column `QN_9`; timestamp `MESS_DATUM`.
- Humidity: `RF_STD`, relative humidity percent (`%`) in the TF product metadata; quality column `QN_8`; timestamp `MESS_DATUM`.
- Quality-code semantics: not documented in the downloaded parameter text/zip metadata. Codes are reported as distributions only; no guessed meanings are applied.

## Processing counts

- Temperature archive rows read: `568879`
- Humidity archive rows read: `486026`
- Temperature scoped rows: `227769`
- Humidity scoped rows: `227226`
- Duplicate temperature timestamps: `0 groups / 0 duplicate rows`
- Duplicate humidity timestamps: `0 groups / 0 duplicate rows`
- Temperature missing UTC hourly slots: `159`
- Humidity missing UTC hourly slots: `702`

## Quality flag distributions

- Temperature `QN_9`: `{"1": 24, "10": 48166, "3": 179579}`
- Humidity `QN_8`: `{"3": 227226}`

## Outlier policy and findings

- No observations are removed by the audit. Temperature outliers are exploratory Tukey fences (1.5×IQR) based on the scoped distribution.
- Humidity outliers are scoped values outside 0–100%, an explicit physical bound stated by the percent unit.
- Temperature: `{"count": 224, "minimum": -19.2, "maximum": 38.1}`
- Humidity: `{"count": 0, "minimum": 11.1, "maximum": 100.0}`

## Station-change and gap evidence

- Multiple geocoded station-period records overlap 2000–2025: 19700910–20220912 elevation 47.72 m, 52.4675/13.4021; 20220913–20250922 elevation 47.74 m, 52.4676/13.402; 20250923–open elevation 47.74 m, 52.4676/13.402
- TU parameter RF_TU: 19950201–20010401, Daten der Temperatur und relativen Feuchte (Stundenwerte) von automatischen Stationen der 1. Generation (MIRIAM/AFMS2, ESAU-Daten); timezone note: Stundenwerte in UTC
- TU parameter RF_TU: 20010401–20260418, Daten der Temperatur und relativen Feuchte (Stundenwerte) generiert aus SYNOP-Meldungen (nach dem 01.04.2001); timezone note: Stundenwerte in UTC
- TU parameter TT_TU: 19950201–20010401, Daten der Temperatur und relativen Feuchte (Stundenwerte) von automatischen Stationen der 1. Generation (MIRIAM/AFMS2, ESAU-Daten); timezone note: Stundenwerte in UTC
- TU parameter TT_TU: 20010401–20260418, Daten der Temperatur und relativen Feuchte (Stundenwerte) generiert aus SYNOP-Meldungen (nach dem 01.04.2001); timezone note: Stundenwerte in UTC
- TF parameter RF_STD: 19810101–20010331, Daten aus SYNOP-Meldungen (FM 12 1981-31.03.2001); timezone note: in UTC
- TF parameter RF_STD: 20010401–20260418, Daten aus SYNOP-Meldungen (FM 12 ab 01.04.2001 mit neuen nationalen Schlüsselgruppen); timezone note: in UTC
- TF parameter TT_STD: 19810101–20010331, Daten aus SYNOP-Meldungen (FM 12 1981-31.03.2001); timezone note: in UTC
- TF parameter TT_STD: 20010401–20260418, Daten aus SYNOP-Meldungen (FM 12 ab 01.04.2001 mit neuen nationalen Schlüsselgruppen); timezone note: in UTC
- Documented temperature missing ranges within scope:
  - `TT_TU`: 2007-02-19T11:00:00+00:00 to 2007-02-19T11:00:00+00:00 (1 missing)
  - `TT_TU`: 2008-11-01T19:00:00+00:00 to 2008-11-01T19:00:00+00:00 (1 missing)
  - `TT_TU`: 2008-11-20T09:00:00+00:00 to 2008-11-20T13:00:00+00:00 (5 missing)
  - `TT_TU`: 2009-01-19T08:00:00+00:00 to 2009-01-19T08:00:00+00:00 (1 missing)
  - `TT_TU`: 2010-03-30T10:00:00+00:00 to 2010-03-31T06:00:00+00:00 (21 missing)
  - `TT_TU`: 2013-05-11T02:00:00+00:00 to 2013-05-13T15:00:00+00:00 (62 missing)
  - `TT_TU`: 2015-06-15T08:00:00+00:00 to 2015-06-16T08:00:00+00:00 (25 missing)
  - `TT_TU`: 2015-10-27T13:00:00+00:00 to 2015-10-29T07:00:00+00:00 (43 missing)
  - `TT_TU`: 2018-06-04T16:00:00+00:00 to 2018-06-04T22:00:00+00:00 (7 missing)
  - `TT_TU`: 2018-06-05T09:00:00+00:00 to 2018-06-06T00:00:00+00:00 (16 missing)
  - `TT_TU`: 2018-06-06T04:00:00+00:00 to 2018-06-06T07:00:00+00:00 (4 missing)
  - `TT_TU`: 2018-06-06T12:00:00+00:00 to 2018-06-07T00:00:00+00:00 (13 missing)
  - `TT_TU`: 2018-06-08T12:00:00+00:00 to 2018-06-12T09:00:00+00:00 (94 missing)
  - `TT_TU`: 2019-09-07T17:00:00+00:00 to 2019-09-09T04:00:00+00:00 (36 missing)
  - `TT_TU`: 2022-08-29T08:00:00+00:00 to 2022-09-02T06:00:00+00:00 (95 missing)
  - `TT_TU`: 2022-09-12T08:00:00+00:00 to 2022-09-13T12:00:00+00:00 (29 missing)
  - `TT_TU`: 2022-09-14T10:00:00+00:00 to 2022-09-14T11:00:00+00:00 (2 missing)
  - `TT_TU`: 2023-04-03T06:00:00+00:00 to 2023-04-03T09:00:00+00:00 (4 missing)
  - `TT_TU`: 2023-04-03T11:00:00+00:00 to 2023-04-03T11:00:00+00:00 (1 missing)
  - `TT_TU`: 2024-04-23T07:00:00+00:00 to 2024-04-23T10:00:00+00:00 (4 missing)
  - `TT_TU`: 2025-07-09T09:00:00+00:00 to 2025-07-09T09:00:00+00:00 (1 missing)
  - `RF_TU`: 2000-09-01T01:00:00+00:00 to 2000-09-01T01:00:00+00:00 (1 missing)
  - `RF_TU`: 2007-02-19T11:00:00+00:00 to 2007-02-19T11:00:00+00:00 (1 missing)
  - `RF_TU`: 2008-11-01T19:00:00+00:00 to 2008-11-01T19:00:00+00:00 (1 missing)
  - `RF_TU`: 2008-11-20T09:00:00+00:00 to 2008-11-20T13:00:00+00:00 (5 missing)
  - `RF_TU`: 2009-01-19T08:00:00+00:00 to 2009-01-19T08:00:00+00:00 (1 missing)
  - `RF_TU`: 2010-03-30T10:00:00+00:00 to 2010-03-31T06:00:00+00:00 (21 missing)
  - `RF_TU`: 2012-07-05T08:00:00+00:00 to 2012-07-06T05:00:00+00:00 (22 missing)
  - `RF_TU`: 2013-05-11T02:00:00+00:00 to 2013-05-13T15:00:00+00:00 (62 missing)
  - `RF_TU`: 2014-03-14T08:00:00+00:00 to 2014-03-17T10:00:00+00:00 (75 missing)
  - `RF_TU`: 2015-06-15T08:00:00+00:00 to 2015-06-16T08:00:00+00:00 (25 missing)
  - `RF_TU`: 2015-10-27T13:00:00+00:00 to 2015-10-29T07:00:00+00:00 (43 missing)
  - `RF_TU`: 2018-06-04T12:00:00+00:00 to 2018-06-04T23:00:00+00:00 (12 missing)
  - `RF_TU`: 2018-06-05T09:00:00+00:00 to 2018-06-06T07:00:00+00:00 (23 missing)
  - `RF_TU`: 2018-06-06T12:00:00+00:00 to 2018-06-07T01:00:00+00:00 (14 missing)
  - `RF_TU`: 2018-06-07T05:00:00+00:00 to 2018-06-07T08:00:00+00:00 (4 missing)
  - `RF_TU`: 2018-06-07T17:00:00+00:00 to 2018-06-07T20:00:00+00:00 (4 missing)
  - `RF_TU`: 2018-06-08T06:00:00+00:00 to 2018-06-08T07:00:00+00:00 (2 missing)
  - `RF_TU`: 2018-06-08T09:00:00+00:00 to 2018-06-12T09:00:00+00:00 (97 missing)
  - `RF_TU`: 2019-05-20T17:00:00+00:00 to 2019-05-28T08:00:00+00:00 (184 missing)
  - `RF_TU`: 2019-06-12T17:00:00+00:00 to 2019-06-13T11:00:00+00:00 (19 missing)
  - `RF_TU`: 2019-09-07T17:00:00+00:00 to 2019-09-09T04:00:00+00:00 (36 missing)
  - `RF_TU`: 2022-08-29T08:00:00+00:00 to 2022-09-02T06:00:00+00:00 (95 missing)
  - `RF_TU`: 2022-09-12T08:00:00+00:00 to 2022-09-14T13:00:00+00:00 (54 missing)
  - `RF_TU`: 2023-04-03T06:00:00+00:00 to 2023-04-03T09:00:00+00:00 (4 missing)
  - `RF_TU`: 2023-04-03T11:00:00+00:00 to 2023-04-03T11:00:00+00:00 (1 missing)
  - `RF_TU`: 2023-07-04T11:00:00+00:00 to 2023-07-04T12:00:00+00:00 (2 missing)
  - `RF_TU`: 2024-04-23T07:00:00+00:00 to 2024-04-23T10:00:00+00:00 (4 missing)
  - `RF_TU`: 2025-07-09T09:00:00+00:00 to 2025-07-09T09:00:00+00:00 (1 missing)
- Humidity zip has no `Metadaten_Fehldaten` file; no additional DWD humidity gap ranges are asserted.

## Merge coverage

- Both products: `227226`
- Temperature only: `543`
- Humidity only: `0`
- Missing from both: `159`
- Merged fraction with both: `0.99692`

## Coverage by year

| Year | Temp present | Temp valid | Humidity present | Humidity valid |
|---:|---:|---:|---:|---:|
| 2000 | 8784/8784 (100.000%) | 8784/8784 (100.000%) | 8783/8784 (99.989%) | 8783/8784 (99.989%) |
| 2001 | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8757/8760 (99.966%) | 8757/8760 (99.966%) |
| 2002 | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8755/8760 (99.943%) | 8755/8760 (99.943%) |
| 2003 | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8760/8760 (100.000%) |
| 2004 | 8784/8784 (100.000%) | 8784/8784 (100.000%) | 8784/8784 (100.000%) | 8784/8784 (100.000%) |
| 2005 | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8760/8760 (100.000%) |
| 2006 | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8760/8760 (100.000%) |
| 2007 | 8759/8760 (99.989%) | 8759/8760 (99.989%) | 8759/8760 (99.989%) | 8759/8760 (99.989%) |
| 2008 | 8778/8784 (99.932%) | 8778/8784 (99.932%) | 8778/8784 (99.932%) | 8778/8784 (99.932%) |
| 2009 | 8759/8760 (99.989%) | 8759/8760 (99.989%) | 8759/8760 (99.989%) | 8759/8760 (99.989%) |
| 2010 | 8739/8760 (99.760%) | 8739/8760 (99.760%) | 8739/8760 (99.760%) | 8739/8760 (99.760%) |
| 2011 | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8760/8760 (100.000%) |
| 2012 | 8784/8784 (100.000%) | 8784/8784 (100.000%) | 8784/8784 (100.000%) | 8784/8784 (100.000%) |
| 2013 | 8698/8760 (99.292%) | 8698/8760 (99.292%) | 8696/8760 (99.269%) | 8696/8760 (99.269%) |
| 2014 | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8760/8760 (100.000%) |
| 2015 | 8692/8760 (99.224%) | 8692/8760 (99.224%) | 8690/8760 (99.201%) | 8690/8760 (99.201%) |
| 2016 | 8784/8784 (100.000%) | 8784/8784 (100.000%) | 8784/8784 (100.000%) | 8784/8784 (100.000%) |
| 2017 | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8760/8760 (100.000%) |
| 2018 | 8760/8760 (100.000%) | 8626/8760 (98.470%) | 8626/8760 (98.470%) | 8626/8760 (98.470%) |
| 2019 | 8760/8760 (100.000%) | 8724/8760 (99.589%) | 8724/8760 (99.589%) | 8724/8760 (99.589%) |
| 2020 | 8784/8784 (100.000%) | 8784/8784 (100.000%) | 8784/8784 (100.000%) | 8784/8784 (100.000%) |
| 2021 | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8760/8760 (100.000%) | 8760/8760 (100.000%) |
| 2022 | 8760/8760 (100.000%) | 8634/8760 (98.562%) | 8633/8760 (98.550%) | 8633/8760 (98.550%) |
| 2023 | 8760/8760 (100.000%) | 8755/8760 (99.943%) | 8751/8760 (99.897%) | 8751/8760 (99.897%) |
| 2024 | 8784/8784 (100.000%) | 8780/8784 (99.954%) | 8562/8784 (97.473%) | 8562/8784 (97.473%) |
| 2025 | 8760/8760 (100.000%) | 8759/8760 (99.989%) | 8758/8760 (99.977%) | 8758/8760 (99.977%) |
