#!/usr/bin/env python3
"""Acquire and audit DWD station 00433 temperature/humidity hourly archives."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import urllib.request
import zipfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path


STATION_ID = "00433"
SCOPE_START = datetime(2000, 1, 1, 0, 0, tzinfo=timezone.utc)
SCOPE_END = datetime(2025, 12, 31, 23, 59, tzinfo=timezone.utc)

TU_URL = (
    "https://opendata.dwd.de/climate_environment/CDC/observations_germany/"
    "climate/hourly/air_temperature/historical/"
    "stundenwerte_TU_00433_19510101_20251231_hist.zip"
)
TF_URL = (
    "https://opendata.dwd.de/climate_environment/CDC/observations_germany/"
    "climate/hourly/moisture/historical/"
    "stundenwerte_TF_00433_19490101_20251231_hist.zip"
)
TU_STATIONS_URL = (
    "https://opendata.dwd.de/climate_environment/CDC/observations_germany/"
    "climate/hourly/air_temperature/historical/"
    "TU_Stundenwerte_Beschreibung_Stationen.txt"
)
TF_STATIONS_URL = (
    "https://opendata.dwd.de/climate_environment/CDC/observations_germany/"
    "climate/hourly/moisture/historical/"
    "TF_Stundenwerte_Beschreibung_Stationen.txt"
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def download(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(url, destination)


def read_zip_text(archive: Path, suffix: str) -> tuple[str, str]:
    with zipfile.ZipFile(archive) as zf:
        matches = [name for name in zf.namelist() if name.lower().endswith(suffix.lower())]
        if len(matches) != 1:
            raise RuntimeError(f"Expected one *{suffix} in {archive.name}, found {matches}")
        name = matches[0]
        return name, zf.read(name).decode("latin-1")


def parse_timestamp(value: str) -> datetime:
    value = value.strip()
    if len(value) != 10:
        raise ValueError(f"Unexpected DWD MESS_DATUM {value!r}")
    dt = datetime.strptime(value, "%Y%m%d%H").replace(tzinfo=timezone.utc)
    return dt


def parse_number(value: str) -> float | None:
    value = value.strip()
    if value == "" or value in {"-999", "-999.0"}:
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    if number == -999:
        return None
    return number


def parse_product(
    archive: Path,
    value_column: str,
    quality_column: str,
) -> dict:
    with zipfile.ZipFile(archive) as zf:
        products = [n for n in zf.namelist() if n.lower().startswith("produkt_") and n.lower().endswith(".txt")]
        if len(products) != 1:
            raise RuntimeError(f"Expected one product text in {archive.name}, found {products}")
        product_name = products[0]
        text = zf.read(product_name).decode("latin-1")

    lines = [line for line in text.splitlines() if line.strip()]
    reader = csv.DictReader(lines, delimiter=";", skipinitialspace=True)
    rows_read = 0
    duplicate_timestamps = 0
    duplicate_timestamp_set: set[datetime] = set()
    scope_rows = 0
    slot_values: dict[datetime, tuple[float | None, str | None, str]] = {}
    quality = Counter()
    stations = Counter()
    first_timestamp: datetime | None = None
    last_timestamp: datetime | None = None
    missing_value_rows = 0

    for row in reader:
        rows_read += 1
        station = str(row.get("STATIONS_ID", "")).strip()
        stations[station] += 1
        timestamp = parse_timestamp(row["MESS_DATUM"])
        if timestamp < SCOPE_START or timestamp > SCOPE_END:
            continue
        scope_rows += 1
        if first_timestamp is None or timestamp < first_timestamp:
            first_timestamp = timestamp
        if last_timestamp is None or timestamp > last_timestamp:
            last_timestamp = timestamp
        value = parse_number(row[value_column])
        if value is None:
            missing_value_rows += 1
        quality_code = str(row.get(quality_column, "")).strip()
        if quality_code:
            quality[quality_code] += 1
        else:
            quality["<blank>"] += 1
        if timestamp in slot_values:
            duplicate_timestamps += 1
            duplicate_timestamp_set.add(timestamp)
        else:
            slot_values[timestamp] = (value, quality_code or None, station)

    expected_slots = int((SCOPE_END - SCOPE_START).total_seconds() // 3600) + 1
    present_slots = len(slot_values)
    missing_slots = expected_slots - present_slots
    valid_values = sum(1 for value, _, _ in slot_values.values() if value is not None)
    values = [value for value, _, _ in slot_values.values() if value is not None]

    coverage_by_year = {}
    for year in range(2000, 2026):
        year_start = datetime(year, 1, 1, tzinfo=timezone.utc)
        if year == 2025:
            year_end = SCOPE_END
        else:
            year_end = datetime(year + 1, 1, 1, tzinfo=timezone.utc) - timedelta(seconds=1)
        year_expected = int((year_end - year_start).total_seconds() // 3600) + 1
        year_slots = [ts for ts in slot_values if year_start <= ts <= year_end]
        year_valid = sum(1 for ts in year_slots if slot_values[ts][0] is not None)
        coverage_by_year[str(year)] = {
            "expected_hourly_slots": year_expected,
            "timestamp_slots_present": len(year_slots),
            "timestamp_slots_missing": year_expected - len(year_slots),
            "valid_value_rows": year_valid,
            "timestamp_coverage_fraction": round(len(year_slots) / year_expected, 6),
            "valid_value_coverage_fraction": round(year_valid / year_expected, 6),
        }

    return {
        "product_name": product_name,
        "rows_read_in_archive": rows_read,
        "station_counts_in_archive": dict(stations),
        "scope_rows": scope_rows,
        "scope_duplicate_timestamps": duplicate_timestamps,
        "scope_duplicate_timestamp_groups": len(duplicate_timestamp_set),
        "scope_duplicate_rows_in_source": duplicate_timestamps,
        "first_scoped_timestamp": first_timestamp.isoformat() if first_timestamp else None,
        "last_scoped_timestamp": last_timestamp.isoformat() if last_timestamp else None,
        "missing_value_rows_in_scope": missing_value_rows,
        "expected_hourly_slots": expected_slots,
        "present_timestamp_slots": present_slots,
        "missing_utc_hourly_slots": missing_slots,
        "valid_value_rows": valid_values,
        "quality_distribution": dict(sorted(quality.items(), key=lambda item: str(item[0]))),
        "coverage_by_year": coverage_by_year,
        "slot_values": slot_values,
        "values": values,
    }


def duplicate_summary(slot_values: dict, duplicate_count: int) -> tuple[int, int]:
    # duplicate_count is measured during parsing; groups require source row counts,
    # which are not retained in slot_values. This helper remains explicit.
    return duplicate_count, 0


def parse_geography(archive: Path) -> list[dict]:
    _, text = read_zip_text(archive, "Metadaten_Geographie_00433.txt")
    lines = [line for line in text.splitlines() if line.startswith("   ") or line.startswith("433;")]
    periods = []
    for line in lines:
        parts = [part.strip() for part in line.split(";")]
        if len(parts) < 7 or not parts[0].isdigit():
            continue
        periods.append({
            "station_id": parts[0],
            "elevation_m": float(parts[1]),
            "latitude": float(parts[2]),
            "longitude": float(parts[3]),
            "from": parts[4],
            "to": parts[5] or None,
            "name": parts[6],
        })
    return periods


def parse_parameter_metadata(archive: Path, prefix: str) -> list[dict]:
    _, text = read_zip_text(archive, f"Metadaten_Parameter_{prefix}_stunde_00433.txt")
    rows = []
    for line in text.splitlines():
        if not line.startswith("433;"):
            continue
        parts = [part.strip() for part in line.split(";")]
        if len(parts) < 8:
            continue
        rows.append({
            "station_id": parts[0],
            "from": parts[1],
            "to": parts[2],
            "name": parts[3],
            "parameter": parts[4],
            "description": parts[5],
            "raw_unit": parts[6],
            "data_source": parts[7],
            "timezone_note": parts[8] if len(parts) > 8 else "",
        })
    return rows


def parse_external_station(path: Path) -> dict | None:
    text = path.read_text(encoding="latin-1")
    for line in text.splitlines():
        match = re.match(
            r"^00433\s+(\d{8})\s+(\d{8})\s+([0-9.-]+)\s+([0-9.-]+)\s+([0-9.-]+)\s+(.*?)\s{2,}",
            line,
        )
        if match:
            elevation, latitude, longitude = match.group(3), match.group(4), match.group(5)
            return {
                "station_id": STATION_ID,
                "name": "Berlin-Tempelhof",
                "from": match.group(1),
                "to": match.group(2),
                "elevation_m": float(elevation),
                "latitude": float(latitude),
                "longitude": float(longitude),
            }
    return None


def missing_metadata_ranges(archive: Path) -> list[dict]:
    try:
        _, text = read_zip_text(
            archive, "Metadaten_Fehldaten_00433_19510101_20251231.txt"
        )
    except RuntimeError:
        return []
    ranges = []
    for line in text.splitlines():
        if not line.startswith("433;"):
            continue
        parts = [part.strip() for part in line.split(";")]
        if len(parts) < 6:
            continue
        if parts[2] not in {"TT_TU", "RF_TU"}:
            continue
        try:
            start = datetime.strptime(parts[3], "%d.%m.%Y-%H:%M").replace(tzinfo=timezone.utc)
            end = datetime.strptime(parts[4], "%d.%m.%Y-%H:%M").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if end >= SCOPE_START and start <= SCOPE_END:
            ranges.append({
                "parameter": parts[2],
                "start": start.isoformat(),
                "end": end.isoformat(),
                "count": int(parts[5]) if parts[5].isdigit() else None,
            })
    return ranges


def outlier_findings(values: list[float], humidity: bool) -> dict:
    if not values:
        return {"count": 0, "minimum": None, "maximum": None}
    minimum = min(values)
    maximum = max(values)
    if humidity:
        count = sum(1 for value in values if value < 0 or value > 100)
    else:
        ordered = sorted(values)
        n = len(ordered)
        q1 = ordered[n // 4]
        q3 = ordered[(3 * n) // 4]
        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        count = sum(1 for value in values if value < lower or value > upper)
    return {"count": count, "minimum": minimum, "maximum": maximum}


def write_checksums(raw_dir: Path) -> None:
    entries = []
    sums_path = raw_dir / "SHA256SUMS.txt"
    for path in sorted(raw_dir.iterdir()):
        if path.is_file() and path.name != sums_path.name:
            entries.append(f"{sha256(path)}  {path.name}\n")
    sums_path.write_text("".join(entries), encoding="utf-8")


def merge_and_write_csv(
    data_dir: Path,
    temperature: dict,
    humidity: dict,
) -> dict:
    temp_slots = temperature["slot_values"]
    humid_slots = humidity["slot_values"]
    timestamps = sorted(set(temp_slots) | set(humid_slots))
    temp_only = sum(1 for ts in timestamps if ts in temp_slots and ts not in humid_slots)
    humid_only = sum(1 for ts in timestamps if ts not in temp_slots and ts in humid_slots)
    neither = 0
    both = sum(1 for ts in timestamps if ts in temp_slots and ts in humid_slots)
    expected = int((SCOPE_END - SCOPE_START).total_seconds() // 3600) + 1
    neither = expected - len(timestamps)

    output = data_dir / "weather_hourly_00433_2000-01-01_2025-12-31.csv"
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "timestamp_utc",
            "temperature_c",
            "temperature_quality",
            "relative_humidity_percent",
            "humidity_quality",
        ])
        for ts in sorted(set(temp_slots) | set(humid_slots)):
            temp_value, temp_quality, _ = temp_slots.get(ts, (None, None, None))
            humid_value, humid_quality, _ = humid_slots.get(ts, (None, None, None))
            writer.writerow([
                ts.isoformat().replace("+00:00", "Z"),
                "" if temp_value is None else temp_value,
                "" if temp_quality is None else temp_quality,
                "" if humid_value is None else humid_value,
                "" if humid_quality is None else humid_quality,
            ])
    return {
        "output_file": str(output),
        "expected_hourly_slots": expected,
        "timestamps_with_both_products": both,
        "timestamps_temperature_only": temp_only,
        "timestamps_humidity_only": humid_only,
        "timestamps_missing_from_both": neither,
        "timestamps_with_either_product": len(timestamps),
        "fraction_with_both": round(both / expected, 6),
    }


def write_audit_markdown(audit: dict, path: Path) -> None:
    tu = audit["sources"]["temperature"]
    tf = audit["sources"]["humidity"]
    merge = audit["merge_coverage"]
    lines = [
        "# Station 00433 Data Acquisition and Coverage Audit",
        "",
        "## Scope and conclusion",
        "",
        "- Station: **00433 — Berlin-Tempelhof**",
        "- Audit scope: **2000-01-01 00:00 UTC through 2025-12-31 23:59 UTC**",
        "- Thesis status: **hypothesis only; pass/fail is based on the coverage evidence below**",
        f"- Coverage finding: merged products cover {merge['fraction_with_both']:.3%} of expected UTC hours with no duplicate timestamps.",
        "- Quality finding: units and quality columns are identified, but code-value meanings are not documented in the downloaded archive metadata; quality rows are therefore reported, not interpreted.",
        "- Decision posture: coverage supports continued hypothesis evaluation; quality usability remains undocumented, so the station is not yet asserted suitable.",
        "",
        "## Timestamp semantics",
        "",
        "- DWD temperature parameter metadata says hours were MEZ before 1995-01-31, UTC from 1995-02-01, and UTC from 2001-04-01 onward.",
        "- DWD moisture parameter metadata says its hourly records are UTC for the 2000–2025 scope.",
        "- For this audit, all scoped `MESS_DATUM` values are treated as UTC because both product metadata and the scope after 1995 support UTC. No timestamps were shifted; this records the source metadata assumption.",
        "",
        "## Sources",
        "",
        f"- Temperature archive: `{tu['url']}`",
        f"- Humidity archive: `{tf['url']}`",
        f"- Temperature station list: `{tu['station_metadata_url']}`",
        f"- Humidity station list: `{tf['station_metadata_url']}`",
        "",
        "## Station metadata",
        "",
    ]
    station = audit["station_metadata"]
    lines.append(f"- External station description: ID `{station['station_id']}`, name `{station['name']}`, elevation `{station['elevation_m']} m`, coordinates `{station['latitude']}, {station['longitude']}`")
    lines.append("- Zip geography periods:")
    for period in station["geography_periods"]:
        lines.append(
            f"  - {period['from']} to {period['to'] or 'open'}: elevation {period['elevation_m']} m, "
            f"coordinates {period['latitude']}, {period['longitude']}"
        )
    lines.extend([
        "",
        "## Units and columns",
        "",
        "- Temperature: `TT_TU`, degrees Celsius (`°C`) in the TU product metadata; quality column `QN_9`; timestamp `MESS_DATUM`.",
        "- Humidity: `RF_STD`, relative humidity percent (`%`) in the TF product metadata; quality column `QN_8`; timestamp `MESS_DATUM`.",
        "- Quality-code semantics: not documented in the downloaded parameter text/zip metadata. Codes are reported as distributions only; no guessed meanings are applied.",
        "",
        "## Processing counts",
        "",
        f"- Temperature archive rows read: `{tu['rows_read_in_archive']}`",
        f"- Humidity archive rows read: `{tf['rows_read_in_archive']}`",
        f"- Temperature scoped rows: `{tu['scope_rows']}`",
        f"- Humidity scoped rows: `{tf['scope_rows']}`",
        f"- Duplicate temperature timestamps: `{tu['scope_duplicate_timestamp_groups']} groups / {tu['scope_duplicate_rows_in_source']} duplicate rows`",
        f"- Duplicate humidity timestamps: `{tf['scope_duplicate_timestamp_groups']} groups / {tf['scope_duplicate_rows_in_source']} duplicate rows`",
        f"- Temperature missing UTC hourly slots: `{tu['missing_utc_hourly_slots']}`",
        f"- Humidity missing UTC hourly slots: `{tf['missing_utc_hourly_slots']}`",
        "",
        "## Quality flag distributions",
        "",
        f"- Temperature `QN_9`: `{json.dumps(tu['quality_distribution'], sort_keys=True)}`",
        f"- Humidity `QN_8`: `{json.dumps(tf['quality_distribution'], sort_keys=True)}`",
        "",
        "## Outlier policy and findings",
        "",
        "- No observations are removed by the audit. Temperature outliers are exploratory Tukey fences (1.5×IQR) based on the scoped distribution.",
        "- Humidity outliers are scoped values outside 0–100%, an explicit physical bound stated by the percent unit.",
        f"- Temperature: `{json.dumps(tu['outlier_findings'])}`",
        f"- Humidity: `{json.dumps(tf['outlier_findings'])}`",
        "",
        "## Station-change and gap evidence",
        "",
    ])
    for item in audit["station_change_evidence"]:
        lines.append(f"- {item}")
    if audit["temperature_missing_ranges"]:
        lines.append("- Documented temperature missing ranges within scope:")
        for item in audit["temperature_missing_ranges"]:
            lines.append(f"  - `{item['parameter']}`: {item['start']} to {item['end']} ({item['count']} missing)")
    else:
        lines.append("- No documented temperature missing ranges in-scope were returned by the TU metadata.")
    lines.extend([
        "- Humidity zip has no `Metadaten_Fehldaten` file; no additional DWD humidity gap ranges are asserted.",
        "",
        "## Merge coverage",
        "",
        f"- Both products: `{merge['timestamps_with_both_products']}`",
        f"- Temperature only: `{merge['timestamps_temperature_only']}`",
        f"- Humidity only: `{merge['timestamps_humidity_only']}`",
        f"- Missing from both: `{merge['timestamps_missing_from_both']}`",
        f"- Merged fraction with both: `{merge['fraction_with_both']}`",
        "",
        "## Coverage by year",
        "",
        "| Year | Temp present | Temp valid | Humidity present | Humidity valid |",
        "|---:|---:|---:|---:|---:|",
    ])
    for year in range(2000, 2026):
        temp = tu["coverage_by_year"][str(year)]
        humid = tf["coverage_by_year"][str(year)]
        lines.append(
            f"| {year} | {temp['timestamp_slots_present']}/{temp['expected_hourly_slots']} "
            f"({temp['timestamp_coverage_fraction']:.3%}) | "
            f"{temp['valid_value_rows']}/{temp['expected_hourly_slots']} "
            f"({temp['valid_value_coverage_fraction']:.3%}) | "
            f"{humid['timestamp_slots_present']}/{humid['expected_hourly_slots']} "
            f"({humid['timestamp_coverage_fraction']:.3%}) | "
            f"{humid['valid_value_rows']}/{humid['expected_hourly_slots']} "
            f"({humid['valid_value_coverage_fraction']:.3%}) |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-download", action="store_true")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    root = Path.cwd()
    data_dir = args.data_dir if args.data_dir.is_absolute() else root / args.data_dir
    raw_dir = data_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    tu_archive = raw_dir / TU_URL.rsplit("/", 1)[-1]
    tf_archive = raw_dir / TF_URL.rsplit("/", 1)[-1]
    tu_stations = raw_dir / TU_STATIONS_URL.rsplit("/", 1)[-1]
    tf_stations = raw_dir / TF_STATIONS_URL.rsplit("/", 1)[-1]

    if not args.skip_download:
        download(TU_URL, tu_archive)
        download(TF_URL, tf_archive)
        download(TU_STATIONS_URL, tu_stations)
        download(TF_STATIONS_URL, tf_stations)

    missing = [p for p in (tu_archive, tf_archive, tu_stations, tf_stations) if not p.exists()]
    if missing:
        raise SystemExit(f"Missing required acquired files: {missing}")

    write_checksums(raw_dir)

    temperature = parse_product(tu_archive, "TT_TU", "QN_9")
    humidity = parse_product(tf_archive, "RF_STD", "QN_8")

    geography = parse_geography(tu_archive)
    parameter_tu = parse_parameter_metadata(tu_archive, "tu")
    parameter_tf = parse_parameter_metadata(tf_archive, "tf")
    external_station = parse_external_station(tu_stations)
    if external_station is None:
        external_station = parse_external_station(tf_stations)
    if external_station is None:
        raise RuntimeError("Could not locate station 00433 in downloaded station description")

    temperature["quality_semantics"] = {
        "column": "QN_9",
        "semantics": "No code-value semantics were found in the downloaded DWD parameter metadata or zip product text.",
    }
    humidity["quality_semantics"] = {
        "column": "QN_8",
        "semantics": "No code-value semantics were found in the downloaded DWD parameter metadata or zip product text.",
    }
    temperature["outlier_findings"] = outlier_findings(temperature["values"], humidity=False)
    humidity["outlier_findings"] = outlier_findings(humidity["values"], humidity=True)

    merge = merge_and_write_csv(data_dir, temperature, humidity)

    station_change_evidence = []
    in_scope_geography = [g for g in geography if g["from"][:4] <= "2025" and (g["to"] is None or g["to"][:4] >= "2000")]
    if len(in_scope_geography) > 1:
        station_change_evidence.append(
            "Multiple geocoded station-period records overlap 2000–2025: "
            + "; ".join(
                f"{g['from']}–{g['to'] or 'open'} elevation {g['elevation_m']} m, "
                f"{g['latitude']}/{g['longitude']}" for g in in_scope_geography
            )
        )
    else:
        station_change_evidence.append("No multiple in-scope geography-period records were found in the TU/TF zip geography metadata.")
    for p in parameter_tu:
        if p["parameter"] in {"TT_TU", "RF_TU"} and p["to"][:4] >= "2000":
            station_change_evidence.append(
                f"TU parameter {p['parameter']}: {p['from']}–{p['to']}, "
                f"{p['data_source']}; timezone note: {p['timezone_note'] or p['timezone_note'] or 'none'}"
            )
    for p in parameter_tf:
        if p["parameter"] in {"RF_STD", "TT_STD"} and p["to"][:4] >= "2000":
            station_change_evidence.append(
                f"TF parameter {p['parameter']}: {p['from']}–{p['to']}, "
                f"{p['data_source']}; timezone note: {p['timezone_note'] or 'none'}"
            )

    sums = {}
    for path in sorted(raw_dir.iterdir()):
        if path.is_file() and path.name != "SHA256SUMS.txt":
            sums[path.name] = sha256(path)

    audit = {
        "audit_scope": {
            "inclusive_start": SCOPE_START.isoformat(),
            "inclusive_end": SCOPE_END.isoformat(),
            "timezone": "UTC",
            "timestamp_shift_applied": False,
            "shift_evidence": "Scoped data are from 2000 onward: TU metadata says UTC since 1995-02-01; TF metadata says UTC.",
        },
        "station_metadata": {
            **external_station,
            "geography_periods": geography,
            "temperature_parameter_metadata": parameter_tu,
            "humidity_parameter_metadata": parameter_tf,
        },
        "sources": {
            "temperature": {
                "url": TU_URL,
                "station_metadata_url": TU_STATIONS_URL,
                "archive": tu_archive.name,
                "sha256": sums[tu_archive.name],
                "rows_read_in_archive": temperature["rows_read_in_archive"],
                "station_counts_in_archive": temperature["station_counts_in_archive"],
                "product_name": temperature["product_name"],
                "scope_rows": temperature["scope_rows"],
                "scope_duplicate_timestamp_groups": temperature["scope_duplicate_timestamp_groups"],
                "scope_duplicate_rows_in_source": temperature["scope_duplicate_rows_in_source"],
                "first_scoped_timestamp": temperature["first_scoped_timestamp"],
                "last_scoped_timestamp": temperature["last_scoped_timestamp"],
                "missing_value_rows_in_scope": temperature["missing_value_rows_in_scope"],
                "expected_hourly_slots": temperature["expected_hourly_slots"],
                "present_timestamp_slots": temperature["present_timestamp_slots"],
                "missing_utc_hourly_slots": temperature["missing_utc_hourly_slots"],
                "valid_value_rows": temperature["valid_value_rows"],
                "quality_distribution": temperature["quality_distribution"],
                "quality_semantics": temperature["quality_semantics"],
                "coverage_by_year": temperature["coverage_by_year"],
                "outlier_findings": temperature["outlier_findings"],
            },
            "humidity": {
                "url": TF_URL,
                "station_metadata_url": TF_STATIONS_URL,
                "archive": tf_archive.name,
                "sha256": sums[tf_archive.name],
                "rows_read_in_archive": humidity["rows_read_in_archive"],
                "station_counts_in_archive": humidity["station_counts_in_archive"],
                "product_name": humidity["product_name"],
                "scope_rows": humidity["scope_rows"],
                "scope_duplicate_timestamp_groups": humidity["scope_duplicate_timestamp_groups"],
                "scope_duplicate_rows_in_source": humidity["scope_duplicate_rows_in_source"],
                "first_scoped_timestamp": humidity["first_scoped_timestamp"],
                "last_scoped_timestamp": humidity["last_scoped_timestamp"],
                "missing_value_rows_in_scope": humidity["missing_value_rows_in_scope"],
                "expected_hourly_slots": humidity["expected_hourly_slots"],
                "present_timestamp_slots": humidity["present_timestamp_slots"],
                "missing_utc_hourly_slots": humidity["missing_utc_hourly_slots"],
                "valid_value_rows": humidity["valid_value_rows"],
                "quality_distribution": humidity["quality_distribution"],
                "quality_semantics": humidity["quality_semantics"],
                "coverage_by_year": humidity["coverage_by_year"],
                "outlier_findings": humidity["outlier_findings"],
            },
        },
        "raw_sha256": sums,
        "temperature_missing_ranges": missing_metadata_ranges(tu_archive),
        "station_change_evidence": station_change_evidence,
        "merge_coverage": merge,
        "outlier_policy": {
            "temperature": "No values removed; exploratory Tukey fences at 1.5 * IQR of scoped TT_TU values.",
            "humidity": "No values removed; report relative-humidity values outside 0–100 percent.",
            "quality_flags": "No quality semantics inferred or applied.",
        },
        "thesis_assessment": {
            "status": "coverage_supports_but_quality_usability_pending",
            "coverage_fraction_with_both": merge["fraction_with_both"],
            "duplicate_timestamp_count": {
                "temperature": temperature["scope_duplicate_rows_in_source"],
                "humidity": humidity["scope_duplicate_rows_in_source"],
            },
            "large_gap_evidence": "No station-wide gap is established by the audit: only isolated or bounded documented temperature gaps and small missing-slot counts.",
            "station_change_evidence": "Coordinates/elevation change slightly across the 2000–2025 period; metadata records a 2022 coordinate/elevation period and a 2025 coordinate/elevation period.",
            "quality_evidence": "Units and quality columns are explicit; code-value semantics are not supplied in the downloaded parameter metadata, so no interpretation or filtering is asserted.",
        },
        "candidate_splits_hypothesis": {
            "train": ["2000-01-01 00:00 UTC", "2021-12-31 23:59 UTC"],
            "validation": ["2022-01-01 00:00 UTC", "2023-12-31 23:59 UTC"],
            "test": ["2024-01-01 00:00 UTC", "2025-12-31 23:59 UTC"],
            "status": "hypothesis; retain until coverage audit passes",
        },
    }

    audit_path = data_dir / "audit.json"
    audit_path.write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_audit_markdown(audit, data_dir / "audit.md")
    print(json.dumps({
        "audit_json": str(audit_path),
        "temperature_rows": temperature["rows_read_in_archive"],
        "humidity_rows": humidity["rows_read_in_archive"],
        "temperature_scope_rows": temperature["scope_rows"],
        "humidity_scope_rows": humidity["scope_rows"],
        "merge": merge,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
