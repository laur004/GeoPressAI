from __future__ import annotations

import csv
import json
import math
import os
import tempfile
import unicodedata
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

import requests
from fwi_chain import STANDARD_PARAMS, advance


OPEN_METEO_URL = "https://archive-api.open-meteo.com/v1/archive"
WEATHER_TIMEZONE = ZoneInfo("Europe/Bucharest")
UTC = timezone.utc
DRY_DAY_PRECIP_MM = 1.0
ANTECEDENT_DAYS = 30
WEATHER_FIELDS = [
    "weather_precision",
    "cell_lat",
    "cell_lon",
    "fwi",
    "fwi_class",
    "tmax",
    "tmin",
    "precip",
    "precip_7d",
    "precip_30d",
    "dry_days",
    "temp12",
    "rh12",
    "wind12",
]
HOURLY_VARIABLES = (
    "temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation"
)
DAILY_VARIABLES = "temperature_2m_max,temperature_2m_min,precipitation_sum"

WeatherFetcher = Callable[..., dict[str, Any]]


def blank_weather(precision: str = "none") -> dict[str, str]:
    return {
        field: precision if field == "weather_precision" else ""
        for field in WEATHER_FIELDS
    }


def _fold_name(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value).casefold()
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _ring_centroid(ring: list[list[float]]) -> tuple[float, float, float]:
    points = [(float(point[0]), float(point[1])) for point in ring]
    if len(points) < 3:
        raise ValueError("County GeoJSON ring must contain at least three points.")
    if points[0] != points[-1]:
        points.append(points[0])

    cross_sum = 0.0
    centroid_x_sum = 0.0
    centroid_y_sum = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        cross = x1 * y2 - x2 * y1
        cross_sum += cross
        centroid_x_sum += (x1 + x2) * cross
        centroid_y_sum += (y1 + y2) * cross

    if abs(cross_sum) < 1e-12:
        return (
            0.0,
            sum(point[0] for point in points[:-1]) / (len(points) - 1),
            sum(point[1] for point in points[:-1]) / (len(points) - 1),
        )
    return (
        abs(cross_sum) / 2.0,
        centroid_x_sum / (3.0 * cross_sum),
        centroid_y_sum / (3.0 * cross_sum),
    )


def _polygon_centroid(polygons: list[list[list[list[float]]]]) -> tuple[float, float]:
    area_total = 0.0
    x_total = 0.0
    y_total = 0.0
    for polygon in polygons:
        for ring_index, ring in enumerate(polygon):
            area, x, y = _ring_centroid(ring)
            weight = area if ring_index == 0 else -area
            area_total += weight
            x_total += x * weight
            y_total += y * weight
    if area_total <= 0:
        raise ValueError("Cannot calculate a valid county polygon centroid.")
    return x_total / area_total, y_total / area_total


def load_county_centroids(geojson_path: Path) -> dict[str, tuple[float, float]]:
    with geojson_path.open(encoding="utf-8") as geojson_file:
        geojson = json.load(geojson_file)

    centroids: dict[str, tuple[float, float]] = {}
    for feature in geojson.get("features", []):
        name = feature.get("properties", {}).get("name")
        geometry = feature.get("geometry") or {}
        if not name or geometry.get("type") not in {"Polygon", "MultiPolygon"}:
            continue
        coordinates = geometry.get("coordinates", [])
        polygons = [coordinates] if geometry["type"] == "Polygon" else coordinates
        centroids[_fold_name(str(name))] = _polygon_centroid(polygons)
    if not centroids:
        raise ValueError(f"No county polygons found in {geojson_path}.")
    return centroids


def _number(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _event_point(
    row: dict[str, str],
    county_centroids: dict[str, tuple[float, float]],
) -> tuple[float, float, str] | None:
    latitude = _number(row.get("latitudine"))
    longitude = _number(row.get("longitudine"))
    if latitude is not None and longitude is not None:
        if -90 <= latitude <= 90 and -180 <= longitude <= 180:
            return latitude, longitude, "cell"

    county = _fold_name((row.get("judet") or "").strip())
    centroid = county_centroids.get(county)
    if centroid is not None:
        return centroid[1], centroid[0], "county"
    return None


def _request_open_meteo(
    latitude: float,
    longitude: float,
    start_date: date,
    end_date: date,
    *,
    hourly: str | None,
    daily: str | None,
    timezone_name: str,
) -> dict[str, Any]:
    params: dict[str, object] = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "timezone": timezone_name,
        "temperature_unit": "celsius",
        "wind_speed_unit": "kmh",
        "precipitation_unit": "mm",
    }
    if hourly:
        params["hourly"] = hourly
    if daily:
        params["daily"] = daily
    response = requests.get(OPEN_METEO_URL, params=params, timeout=60)
    if not response.ok:
        raise RuntimeError(
            f"Open-Meteo request failed ({response.status_code}): "
            f"{response.text[:500]}"
        )
    payload = response.json()
    if payload.get("error"):
        raise RuntimeError(
            f"Open-Meteo error: {payload.get('reason', 'unknown error')}"
        )
    return payload


def _local_noon_utc(day: date) -> datetime:
    return datetime.combine(day, time(hour=12), tzinfo=WEATHER_TIMEZONE).astimezone(UTC)


def _parse_utc_hourly(
    payload: dict[str, Any],
) -> dict[datetime, dict[str, float | None]]:
    hourly = payload.get("hourly")
    if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list):
        raise ValueError("Open-Meteo response is missing hourly time series.")
    times = hourly["time"]
    values = {
        field: hourly.get(field)
        for field in (
            "temperature_2m",
            "relative_humidity_2m",
            "wind_speed_10m",
            "precipitation",
        )
    }
    if any(
        not isinstance(series, list) or len(series) != len(times)
        for series in values.values()
    ):
        raise ValueError("Open-Meteo hourly arrays are incomplete or misaligned.")

    parsed: dict[datetime, dict[str, float | None]] = {}
    for index, timestamp in enumerate(times):
        parsed_time = datetime.fromisoformat(timestamp)
        if parsed_time.tzinfo is None:
            parsed_time = parsed_time.replace(tzinfo=UTC)
        parsed[parsed_time.astimezone(UTC)] = {
            field: _number(series[index]) for field, series in values.items()
        }
    return parsed


def _fwi_for_day(
    hourly: dict[datetime, dict[str, float | None]], event_day: date
) -> float | None:
    state = STANDARD_PARAMS.initial_state
    result: float | None = None
    first_day = date(event_day.year, 1, 1)
    for day_offset in range((event_day - first_day).days + 1):
        current_day = first_day + timedelta(days=day_offset)
        noon = _local_noon_utc(current_day)
        noon_observation = hourly.get(noon)
        if noon_observation is None:
            return None

        temperature = noon_observation["temperature_2m"]
        humidity = noon_observation["relative_humidity_2m"]
        wind = noon_observation["wind_speed_10m"]
        previous_day_rain = [
            hourly.get(noon - timedelta(hours=hours), {}).get("precipitation")
            for hours in range(23, -1, -1)
        ]
        if (
            temperature is None
            or humidity is None
            or wind is None
            or any(value is None for value in previous_day_rain)
        ):
            return None

        output = advance(
            state,
            month=current_day.month,
            temperature_c=temperature,
            relative_humidity_pct=humidity,
            wind_speed_kmh=wind,
            rain_24h_mm=sum(
                value for value in previous_day_rain if value is not None
            ),
            params=STANDARD_PARAMS,
        )
        state = output.state
        result = output.fwi
    return result


def effis_fwi_class(value: float | None) -> str | None:
    if value is None or not math.isfinite(value) or value < 0:
        return None
    if value < 11.2:
        return "low"
    if value < 21.3:
        return "moderate"
    if value < 38.0:
        return "high"
    if value < 50.0:
        return "very_high"
    if value <= 70.0:
        return "extreme"
    return "very_extreme"


def _daily_values(payload: dict[str, Any]) -> dict[date, dict[str, float | None]]:
    daily = payload.get("daily")
    if not isinstance(daily, dict) or not isinstance(daily.get("time"), list):
        raise ValueError("Open-Meteo response is missing daily time series.")
    times = daily["time"]
    fields = ("temperature_2m_max", "temperature_2m_min", "precipitation_sum")
    if any(
        not isinstance(daily.get(field), list) or len(daily[field]) != len(times)
        for field in fields
    ):
        raise ValueError("Open-Meteo daily arrays are incomplete or misaligned.")
    return {
        date.fromisoformat(raw_day): {
            "temperature_2m_max": _number(daily["temperature_2m_max"][index]),
            "temperature_2m_min": _number(daily["temperature_2m_min"][index]),
            "precipitation_sum": _number(daily["precipitation_sum"][index]),
        }
        for index, raw_day in enumerate(times)
    }


def _antecedent_values(
    daily: dict[date, dict[str, float | None]], event_day: date
) -> tuple[float | None, float | None, int | None]:
    precip = {day: values["precipitation_sum"] for day, values in daily.items()}

    def total(days: int) -> float | None:
        values = [
            precip.get(event_day - timedelta(days=offset))
            for offset in range(1, days + 1)
        ]
        if any(value is None for value in values):
            return None
        return round(sum(value for value in values if value is not None), 2)

    dry_count = 0
    for offset in range(1, ANTECEDENT_DAYS + 1):
        amount = precip.get(event_day - timedelta(days=offset))
        if amount is None:
            return total(7), total(30), None
        if amount >= DRY_DAY_PRECIP_MM:
            break
        dry_count += 1
    return total(7), total(30), dry_count


def _county_noon_values(
    hourly: dict[datetime, dict[str, float | None]], event_day: date
) -> tuple[float | None, float | None, float | None]:
    values = hourly.get(_local_noon_utc(event_day))
    if values is None:
        return None, None, None
    return (
        values["temperature_2m"],
        values["relative_humidity_2m"],
        values["wind_speed_10m"],
    )


def weather_for_event(
    row: dict[str, str],
    county_centroids: dict[str, tuple[float, float]],
    fetcher: WeatherFetcher | None = None,
    hourly_cache: dict[
        tuple[float, float, date], dict[datetime, dict[str, float | None]]
    ]
    | None = None,
    hourly_cell_cache: dict[tuple[float, float, date], tuple[float, float]]
    | None = None,
    daily_cache: dict[
        tuple[float, float, date], dict[date, dict[str, float | None]]
    ]
    | None = None,
    county_noon_cache: dict[
        tuple[str, date], tuple[float | None, float | None, float | None]
    ]
    | None = None,
) -> dict[str, str]:
    if fetcher is None:
        fetcher = _request_open_meteo
    if hourly_cache is None:
        hourly_cache = {}
    if hourly_cell_cache is None:
        hourly_cell_cache = {}
    if daily_cache is None:
        daily_cache = {}
    if county_noon_cache is None:
        county_noon_cache = {}

    raw_event_day = (row.get("data_eveniment") or "").strip()
    county = (row.get("judet") or "").strip()
    if not raw_event_day or not county:
        return blank_weather("none")
    event_day = date.fromisoformat(raw_event_day)
    point = _event_point(row, county_centroids)
    if point is None:
        return blank_weather("none")
    latitude, longitude, precision = point
    weather = blank_weather(precision)

    daily_start = event_day - timedelta(days=ANTECEDENT_DAYS)
    daily_key = (round(latitude, 5), round(longitude, 5), event_day)
    if daily_key not in daily_cache:
        daily_payload = fetcher(
            latitude,
            longitude,
            daily_start,
            event_day,
            hourly=None,
            daily=DAILY_VARIABLES,
            timezone_name="Europe/Bucharest",
        )
        daily_cache[daily_key] = _daily_values(daily_payload)
    daily = daily_cache[daily_key]
    event_daily = daily.get(event_day)
    if event_daily is None:
        raise ValueError(f"Open-Meteo response does not include D0 {event_day}.")
    precip_7d, precip_30d, dry_days = _antecedent_values(daily, event_day)

    hourly_start = date(event_day.year, 1, 1) - timedelta(days=1)
    hourly_end = event_day + timedelta(days=1)
    hourly_key = (round(latitude, 5), round(longitude, 5), event_day)
    if hourly_key not in hourly_cache:
        hourly_payload = fetcher(
            latitude,
            longitude,
            hourly_start,
            hourly_end,
            hourly=HOURLY_VARIABLES,
            daily=None,
            timezone_name="UTC",
        )
        hourly_cache[hourly_key] = _parse_utc_hourly(hourly_payload)
        returned_latitude = _number(hourly_payload.get("latitude"))
        returned_longitude = _number(hourly_payload.get("longitude"))
        if returned_latitude is None or returned_longitude is None:
            if precision == "cell":
                raise ValueError("Open-Meteo did not return the weather-cell coordinates.")
            returned_latitude, returned_longitude = latitude, longitude
        hourly_cell_cache[hourly_key] = (returned_latitude, returned_longitude)
    hourly = hourly_cache[hourly_key]
    fwi = _fwi_for_day(hourly, event_day)

    county_key = _fold_name(county)
    if precision == "county":
        temp12, rh12, wind12 = _county_noon_values(hourly, event_day)
    else:
        county_center = county_centroids.get(county_key)
        if county_center is None:
            temp12, rh12, wind12 = None, None, None
        else:
            county_lat, county_lon = county_center[1], county_center[0]
            noon_key = (county_key, event_day)
            if noon_key not in county_noon_cache:
                noon_utc = _local_noon_utc(event_day)
                county_hourly = fetcher(
                    county_lat,
                    county_lon,
                    noon_utc.date() - timedelta(days=1),
                    noon_utc.date() + timedelta(days=1),
                    hourly=HOURLY_VARIABLES,
                    daily=None,
                    timezone_name="UTC",
                )
                county_noon_cache[noon_key] = _county_noon_values(
                    _parse_utc_hourly(county_hourly), event_day
                )
            temp12, rh12, wind12 = county_noon_cache[noon_key]

    cell_latitude, cell_longitude = (
        hourly_cell_cache[hourly_key] if precision == "cell" else (None, None)
    )
    weather.update(
        {
            "cell_lat": "" if cell_latitude is None else str(cell_latitude),
            "cell_lon": "" if cell_longitude is None else str(cell_longitude),
            "fwi": "" if fwi is None else str(round(fwi, 2)),
            "fwi_class": effis_fwi_class(fwi) or "",
            "tmax": (
                ""
                if event_daily["temperature_2m_max"] is None
                else str(event_daily["temperature_2m_max"])
            ),
            "tmin": (
                ""
                if event_daily["temperature_2m_min"] is None
                else str(event_daily["temperature_2m_min"])
            ),
            "precip": (
                ""
                if event_daily["precipitation_sum"] is None
                else str(event_daily["precipitation_sum"])
            ),
            "precip_7d": "" if precip_7d is None else str(precip_7d),
            "precip_30d": "" if precip_30d is None else str(precip_30d),
            "dry_days": "" if dry_days is None else str(dry_days),
            "temp12": "" if temp12 is None else str(temp12),
            "rh12": "" if rh12 is None else str(rh12),
            "wind12": "" if wind12 is None else str(wind12),
        }
    )
    return weather


def _load_checkpoint(
    path: Path, required_fields: set[str]
) -> dict[str, dict[str, str]]:
    if not path.is_file() or path.stat().st_size == 0:
        return {}
    with path.open(encoding="utf-8-sig", newline="") as checkpoint_file:
        reader = csv.DictReader(checkpoint_file)
        if not reader.fieldnames or "id_eveniment" not in reader.fieldnames:
            raise ValueError(f"Invalid weather checkpoint: {path}")
        if not required_fields.issubset(reader.fieldnames):
            return {}
        return {
            row["id_eveniment"]: row
            for row in reader
            if row.get("id_eveniment")
            and row.get("weather_precision") in {"cell", "county", "none"}
        }


def _normalize_boolean_fields(row: dict[str, str]) -> dict[str, str]:
    for field in ("data_sigura", "cauza_umana"):
        value = row.get(field, "").strip().casefold()
        if value in {"true", "false"}:
            row[field] = value
    return row


def _write_checkpoint(
    path: Path, fields: list[str], rows: list[dict[str, str]]
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8-sig",
            newline="",
            dir=path.parent,
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = temporary_file.name
            writer = csv.DictWriter(temporary_file, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary_path, path)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.unlink(temporary_path)


def meteo_enrichment(
    input_path: Path,
    output_path: Path,
    geojson_path: Path,
    fetcher: WeatherFetcher | None = None,
) -> Path:
    with input_path.open(encoding="utf-8-sig", newline="") as input_file:
        reader = csv.DictReader(input_file)
        source_fields = reader.fieldnames or []
        rows = list(reader)
    required = {
        "id_eveniment",
        "data_eveniment",
        "judet",
        "latitudine",
        "longitudine",
    }
    if missing := required - set(source_fields):
        raise ValueError(f"Input is missing required columns: {sorted(missing)}")
    event_ids = [row.get("id_eveniment", "") for row in rows]
    if any(not event_id for event_id in event_ids) or len(event_ids) != len(set(event_ids)):
        raise ValueError(f"Missing or duplicate event IDs in {input_path}.")

    output_fields = [
        *source_fields,
        *[field for field in WEATHER_FIELDS if field not in source_fields],
    ]
    completed = _load_checkpoint(output_path, set(output_fields))
    county_centroids = load_county_centroids(geojson_path)
    hourly_cache: dict[
        tuple[float, float, date], dict[datetime, dict[str, float | None]]
    ] = {}
    hourly_cell_cache: dict[tuple[float, float, date], tuple[float, float]] = {}
    daily_cache: dict[
        tuple[float, float, date], dict[date, dict[str, float | None]]
    ] = {}
    county_noon_cache: dict[
        tuple[str, date], tuple[float | None, float | None, float | None]
    ] = {}
    result_rows: list[dict[str, str]] = []

    for index, source_row in enumerate(rows, start=1):
        event_id = source_row["id_eveniment"]
        if event_id in completed:
            result_rows.append(_normalize_boolean_fields(dict(completed[event_id])))
            continue
        enriched = _normalize_boolean_fields(dict(source_row))
        enriched.update(
            weather_for_event(
                source_row,
                county_centroids,
                fetcher=fetcher,
                hourly_cache=hourly_cache,
                hourly_cell_cache=hourly_cell_cache,
                daily_cache=daily_cache,
                county_noon_cache=county_noon_cache,
            )
        )
        result_rows.append(enriched)
        _write_checkpoint(output_path, output_fields, result_rows)
        print(
            f"Weather {index}/{len(rows)}: {event_id} "
            f"({enriched['weather_precision']})",
            flush=True,
        )
    _write_checkpoint(output_path, output_fields, result_rows)
    return output_path
