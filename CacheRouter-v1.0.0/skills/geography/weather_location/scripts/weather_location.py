#!/usr/bin/env python3
"""
weather-location skill - supports two modes:
1. Latitude + longitude + time → returns weather data, automatically performs reverse geocoding to get location name and saves to CSV
2. Latitude + longitude (without time) → returns the location name via reverse geocoding
Only accepts latitude/longitude input, does not support city names.
"""

import argparse
import csv
import json
import sys
import time
import random
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests

# List of meteorological variables
HOURLY_VARIABLES = [
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "apparent_temperature",
    "precipitation",
    "rain",
    "snowfall",
    "weather_code",
    "pressure_msl",
    "surface_pressure",
    "cloud_cover",
    "wind_speed_10m",
    "wind_direction_10m",
    "wind_gusts_10m",
    "visibility",
    "shortwave_radiation",
]

# CSV column definitions (including UTC and BJT columns for query and data times)
CSV_COLUMNS = [
    "query_time_utc",
    "query_time_bjt",
    "location_name",
    "alias_name",
    "latitude",
    "longitude",
    "elevation",
    "data_time_utc",
    "data_time_bjt",
    "query_type",
] + HOURLY_VARIABLES

# API endpoints
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
HISTORICAL_URL = "https://archive-api.open-meteo.com/v1/archive"
REVERSE_GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"

# Beijing timezone
BEIJING_TZ = timezone(timedelta(hours=8))


# ============================================================
# Generic GET request with retry (exponential backoff + jitter)
# ============================================================
def get_with_retry(url, params=None, max_retries=3, timeout=30):
    """
    GET request retry with exponential backoff + jitter.
    Specifically designed for Open-Meteo third‑party APIs.
    """
    resp = None
    for attempt in range(max_retries):
        try:
            resp = requests.get(url, params=params, timeout=timeout)
            
            # 1. Success (2xx) – return immediately
            if 200 <= resp.status_code < 300:
                return resp
            
            # 2. Client errors (4xx, except 429) – do not retry
            if 400 <= resp.status_code < 500 and resp.status_code != 429:
                return resp
            
            # 3. 429 or 5xx (including 503) – prepare for retry
            if attempt == max_retries - 1:
                break

            sleep_time = (2 ** attempt) + random.uniform(0, 1)
            print(f"[Retry-Weather] Attempt {attempt+1} failed (status {resp.status_code}), retrying in {sleep_time:.2f}s...", file=sys.stderr)
            time.sleep(sleep_time)

        except (requests.ConnectionError, requests.Timeout) as e:
            if attempt == max_retries - 1:
                break
            sleep_time = (2 ** attempt) + random.uniform(0, 1)
            print(f"[Retry-Weather] Network error: {e}, retrying in {sleep_time:.2f}s...", file=sys.stderr)
            time.sleep(sleep_time)
    
    # Retries exhausted
    if resp is None:
        raise Exception(f"Request failed after {max_retries} retries: no network response (URL: {url})")
    else:
        raise Exception(f"Request failed after {max_retries} retries, status: {resp.status_code} (URL: {url})")


def reverse_geocode(lat: float, lon: float) -> str:
    """
    Reverse geocode to get location name from latitude/longitude.
    Returns: location name (e.g., "Beijing, China"), or empty string on failure.
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "count": 1,
        "language": "en",   # return location name in English for paper/GitHub readiness
        "format": "json",
    }
    try:
        resp = get_with_retry(REVERSE_GEOCODING_URL, params, max_retries=2, timeout=10)
        if resp.status_code != 200:
            return ""
        data = resp.json()
        results = data.get("results", [])
        if not results:
            return ""
        loc = results[0]
        name = loc.get("display_name") or loc.get("name") or ""
        if len(name) > 50:
            name = name[:50]
        return name
    except Exception:
        return ""


def parse_location(location_str: str) -> dict:
    """
    Parse latitude/longitude input.
    Format: "latitude,longitude" (e.g., "39.9,116.4")
    Returns: {"latitude": float, "longitude": float, "name": str}
    """
    location_str = location_str.strip()
    
    if "," not in location_str:
        raise ValueError(
            f"Invalid latitude/longitude format: '{location_str}'\n"
            "Please use comma‑separated format, e.g.: 39.9,116.4"
        )
    
    parts = location_str.split(",")
    if len(parts) != 2:
        raise ValueError(
            f"Invalid format: '{location_str}' – must contain exactly one comma."
        )
    
    try:
        lat = float(parts[0].strip())
        lon = float(parts[1].strip())
    except ValueError:
        raise ValueError(
            f"Invalid format: '{location_str}' – latitude and longitude must be numbers.\nExample: 39.9,116.4"
        )
    
    if not (-90 <= lat <= 90):
        raise ValueError(f"Latitude {lat} out of range [-90, 90]")
    if not (-180 <= lon <= 180):
        raise ValueError(f"Longitude {lon} out of range [-180, 180]")
    
    geocode_name = reverse_geocode(lat, lon)
    
    return {
        "latitude": lat,
        "longitude": lon,
        "name": geocode_name,
    }


def parse_datetime(dt_str: str) -> datetime:
    """
    Parse datetime string, treat input as Beijing Time (BJT), return UTC datetime.
    For example, user input "2026-07-10 14:30:00" is treated as BJT, internally converted to UTC "2026-07-10 06:30:00".
    """
    dt_str = dt_str.strip()
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y/%m/%d",
    ]
    for fmt in formats:
        try:
            dt_naive = datetime.strptime(dt_str, fmt)
            dt_bjt = dt_naive.replace(tzinfo=BEIJING_TZ)
            dt_utc = dt_bjt.astimezone(timezone.utc)
            return dt_utc
        except ValueError:
            continue
    raise ValueError(
        f"Cannot parse datetime: '{dt_str}', supported formats: YYYY-MM-DD HH:MM:SS or YYYY-MM-DD"
    )


def fetch_forecast(lat: float, lon: float, target_dt_utc: datetime) -> dict:
    """
    Fetch forecast weather data (future).
    target_dt_utc: UTC time.
    """
    start_hour = target_dt_utc.strftime("%Y-%m-%dT%H:%M")
    end_hour = target_dt_utc.strftime("%Y-%m-%dT%H:%M")

    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": ",".join(HOURLY_VARIABLES),
        "start_hour": start_hour,
        "end_hour": end_hour,
        "timezone": "UTC",
        "wind_speed_unit": "kmh",
        "temperature_unit": "celsius",
        "precipitation_unit": "mm",
    }

    try:
        resp = get_with_retry(FORECAST_URL, params, max_retries=3, timeout=30)
        if resp.status_code != 200:
            raise Exception(f"Forecast API request failed: HTTP {resp.status_code}")
        data = resp.json()
    except Exception as e:
        raise Exception(f"Forecast API request error: {str(e)}")

    if "error" in data:
        raise Exception(f"API error: {data.get('reason', 'Unknown error')}")

    return data


def fetch_historical(lat: float, lon: float, target_dt_utc: datetime) -> dict:
    """
    Fetch historical weather data (past).
    target_dt_utc: UTC time.
    """
    date_str = target_dt_utc.strftime("%Y-%m-%d")

    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": ",".join(HOURLY_VARIABLES),
        "start_date": date_str,
        "end_date": date_str,
        "timezone": "UTC",
        "wind_speed_unit": "kmh",
        "temperature_unit": "celsius",
        "precipitation_unit": "mm",
    }

    try:
        resp = get_with_retry(HISTORICAL_URL, params, max_retries=3, timeout=30)
        if resp.status_code != 200:
            raise Exception(f"Historical API request failed: HTTP {resp.status_code}")
        data = resp.json()
    except Exception as e:
        raise Exception(f"Historical API request error: {str(e)}")

    if "error" in data:
        raise Exception(f"API error: {data.get('reason', 'Unknown error')}")

    return data


def extract_hourly_data(api_data: dict, target_dt_utc: datetime) -> dict:
    """Extract hourly weather data for the target hour from the API response."""
    hourly = api_data.get("hourly", {})
    times = hourly.get("time", [])

    if not times:
        raise Exception("API response contains no hourly data")

    target_hour_str = target_dt_utc.strftime("%Y-%m-%dT%H:%M")

    target_idx = None
    for i, t in enumerate(times):
        if t == target_hour_str:
            target_idx = i
            break

    if target_idx is None:
        target_ts = target_dt_utc.timestamp()
        min_diff = float("inf")
        for i, t in enumerate(times):
            try:
                dt = datetime.strptime(t, "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
                diff = abs(dt.timestamp() - target_ts)
                if diff < min_diff:
                    min_diff = diff
                    target_idx = i
            except ValueError:
                continue

    if target_idx is None:
        raise Exception(f"Cannot find data for time {target_hour_str}")

    result = {"data_time": times[target_idx]}
    for var in HOURLY_VARIABLES:
        values = hourly.get(var, [])
        result[var] = values[target_idx] if target_idx < len(values) else None

    return result


def save_to_csv(record: dict, output_dir: str) -> str:
    """Append a record to the CSV file."""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    csv_file = output_path / "weather_data.csv"

    file_exists = csv_file.exists()

    with open(csv_file, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        if not file_exists:
            writer.writeheader()
        writer.writerow(record)

    return str(csv_file)


def format_datetime_no_tz(dt: datetime) -> str:
    """Format datetime as string without timezone: YYYY-MM-DD HH:MM:SS"""
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def main():
    parser = argparse.ArgumentParser(
        description="weather-location skill: query location name or weather by latitude/longitude"
    )
    parser.add_argument(
        "--location",
        required=True,
        help='Latitude/longitude: "latitude,longitude", e.g. "39.9,116.4"'
    )
    parser.add_argument(
        "--name",
        required=False,
        default="",
        help="Location alias (optional), provided by the LLM based on context, used for CSV recording. If not provided, uses the reverse‑geocoded name."
    )
    parser.add_argument(
        "--datetime",
        required=False,
        default="",
        help='Datetime (optional): "YYYY-MM-DD HH:MM:SS" or "YYYY-MM-DD", input treated as Beijing Time, internally converted to UTC'
    )
    parser.add_argument(
        "--output-dir",
        default="Data/weather-location",
        help="CSV output directory (only effective when querying weather), default: Data/weather-location",
    )
    args = parser.parse_args()

    try:
        loc = parse_location(args.location)
        lat = loc["latitude"]
        lon = loc["longitude"]
        geocode_name = loc.get("name", "")

        lat_display = round(lat, 4)
        lon_display = round(lon, 4)

        location_name = geocode_name if geocode_name else "Unknown"
        alias_name = args.name.strip() if args.name.strip() else location_name

        if not args.datetime:
            if not geocode_name and not args.name.strip():
                display_name = f"Unknown coordinates ({lat_display},{lon_display})"
            elif geocode_name:
                display_name = location_name
            else:
                display_name = f"Unknown ({lat_display},{lon_display})"
            
            output = {
                "status": "success",
                "mode": "location_only",
                "location": {
                    "name": location_name if geocode_name else display_name,
                    "alias": alias_name,
                    "latitude": lat_display,
                    "longitude": lon_display,
                }
            }
            print(json.dumps(output, ensure_ascii=False, indent=2))
            return

        target_dt_utc = parse_datetime(args.datetime)
        now_utc = datetime.now(timezone.utc)
        now_bjt = now_utc.astimezone(BEIJING_TZ)

        if target_dt_utc <= now_utc:
            query_type = "historical"
            api_data = fetch_historical(lat, lon, target_dt_utc)
        else:
            query_type = "forecast"
            api_data = fetch_forecast(lat, lon, target_dt_utc)

        weather = extract_hourly_data(api_data, target_dt_utc)

        data_time_str = weather["data_time"]
        data_time_utc = datetime.strptime(data_time_str, "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
        data_time_bjt = data_time_utc.astimezone(BEIJING_TZ)

        query_time_utc_str = format_datetime_no_tz(now_utc)
        query_time_bjt_str = format_datetime_no_tz(now_bjt)
        data_time_utc_str = format_datetime_no_tz(data_time_utc)
        data_time_bjt_str = format_datetime_no_tz(data_time_bjt)

        record = {
            "query_time_utc": query_time_utc_str,
            "query_time_bjt": query_time_bjt_str,
            "location_name": location_name,
            "alias_name": alias_name,
            "latitude": lat_display,
            "longitude": lon_display,
            "elevation": api_data.get("elevation", ""),
            "data_time_utc": data_time_utc_str,
            "data_time_bjt": data_time_bjt_str,
            "query_type": query_type,
        }
        for var in HOURLY_VARIABLES:
            record[var] = weather.get(var, "")

        csv_path = save_to_csv(record, args.output_dir)

        output = {
            "status": "success",
            "mode": "weather",
            "location": {
                "name": location_name,
                "alias": alias_name,
                "geocode_name": geocode_name if geocode_name else None,
                "latitude": lat_display,
                "longitude": lon_display,
                "elevation": record["elevation"],
            },
            "query_type": query_type,
            "query_time_utc": query_time_utc_str,
            "query_time_bjt": query_time_bjt_str,
            "data_time_utc": data_time_utc_str,
            "data_time_bjt": data_time_bjt_str,
            "weather_data": {var: weather.get(var) for var in HOURLY_VARIABLES},
            "csv_file": csv_path,
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))

    except Exception as e:
        error_output = {"status": "error", "message": str(e)}
        print(json.dumps(error_output, ensure_ascii=False))


if __name__ == "__main__":
    main()