---
name: weather-location
description: Query the location name or weather based on latitude and longitude. There are two modes: enter only the latitude and longitude to return the location name; enter the latitude and longitude plus time to return weather data (automatically perform reverse geocoding to obtain the location name, support alias records). Both UTC and Beijing time are saved in the CSV.
---

# weather-location Skill

## Function
This skill provides two usage modes:
1. **Location name lookup**: Input latitude and longitude, return the place name corresponding to those coordinates (via reverse geocoding).
2. **Weather query**: Input latitude and longitude plus a date/time, return complete meteorological data (temperature, humidity, wind speed, etc.) for that coordinate at the specified moment, while recording the place name, alias, UTC time, and Beijing time to a CSV.

**Core design**:
- The `--location` parameter **must be latitude and longitude** (e.g. `39.9,116.4`); city names are not supported.
- The `--name` parameter is used to receive a place name (e.g. "Tiananmen"); this name is **only saved as an alias in the CSV** and does not participate in the weather query logic.
- **The input time defaults to Beijing Time (BJT, UTC+8)**; the script automatically converts it to UTC time internally when calling the Open-Meteo API.
- Time data is saved in both UTC and Beijing Time (UTC+8) for ease of analysis.

## Applicable Scenarios
- You have latitude and longitude coordinates and need to look up the corresponding place name.
- You have latitude and longitude coordinates and need to query the weather at that location.
- After obtaining coordinates via `location-weather`, use this skill to query the weather and optionally record an alias for that coordinate.
- When the model knows the common name for a coordinate, it can pass it via the `--name` parameter for easy identification in the CSV.

## Prerequisites
- Data source: Open-Meteo API (free and public, no API Key required)
- Data granularity: minimum meteorological data granularity is hourly
- Historical data range: 1940 to present (ERA5 reanalysis data)
- Forecast data range: up to 16 days from the current moment
- Time zone: input time defaults to Beijing Time (BJT, UTC+8), automatically converted internally

## Input Parameters
| Parameter | Type | Required | Default | Description |
|----------|------|----------|--------|-------------|
| --location | str | Yes | - | Latitude and longitude, format "latitude,longitude", e.g. "39.9,116.4" (**must be latitude/longitude, city names are not supported**) |
| --name | str | No | - | Location alias, provided by the model based on the user's question context, e.g. "Tiananmen", "Peking University". This name is used only for CSV recording and does not affect the query logic. If not provided, it defaults to the reverse-geocoded result. |
| --datetime | str | No | - | Date and time (optional), format "YYYY-MM-DD HH:MM:SS" or "YYYY-MM-DD", **input is treated as Beijing Time (BJT, UTC+8)**, automatically converted to UTC for the query. If not provided, only the place name is returned. |
| --output-dir | str | No | Data/weather-location | CSV output directory (only effective when querying weather) |

## Usage Examples

### Mode 1: Query place name (latitude/longitude only)
python scripts/weather_location.py --location "39.9,116.4"

### Mode 2: Query place name with a specified alias
python scripts/weather_location.py --location "39.9,116.4" --name "Haidian District Center"

### Mode 3: Query weather (latitude/longitude + Beijing Time)
python scripts/weather_location.py --location "39.9,116.4" --datetime "2026-07-10 14:00:00"

### Mode 4: Query weather with a specified alias (recommended)
python scripts/weather_location.py --location "39.9042,116.4074" --name "Tiananmen" --datetime "2026-07-10 14:00:00"

## CSV Column Description
| Column | Description |
|--------|-------------|
| query_time_utc | Query time (UTC, format YYYY-MM-DD HH:MM:SS) |
| query_time_bjt | Query time (Beijing Time UTC+8, format YYYY-MM-DD HH:MM:SS) |
| location_name | Place name obtained via reverse geocoding (primary name); "Unknown" on failure |
| alias_name | Alias provided by the user (defaults to location_name if not provided) |
| latitude | Latitude (4 decimal places) |
| longitude | Longitude (4 decimal places) |
| elevation | Elevation |
| data_time_utc | Data time (UTC, format YYYY-MM-DD HH:MM:SS) |
| data_time_bjt | Data time (Beijing Time UTC+8, format YYYY-MM-DD HH:MM:SS) |
| query_type | Historical/Forecast |
| temperature_2m | 2m air temperature (degC) |
| relative_humidity_2m | 2m relative humidity (%) |
| dew_point_2m | 2m dew point temperature (degC) |
| apparent_temperature | Apparent temperature (degC) |
| precipitation | Precipitation (rain + snow) (mm) |
| rain | Rainfall (mm) |
| snowfall | Snowfall (cm) |
| weather_code | WMO weather code |
| pressure_msl | Mean sea-level pressure (hPa) |
| surface_pressure | Surface pressure (hPa) |
| cloud_cover | Total cloud cover (%) |
| wind_speed_10m | 10m wind speed (km/h) |
| wind_direction_10m | 10m wind direction (deg) |
| wind_gusts_10m | 10m wind gusts (km/h) |
| visibility | Visibility (m) |
| shortwave_radiation | Shortwave radiation (W/m2) |

## Alias Usage Notes (Important)
- The `--name` parameter is provided by the **model based on the context of the user's question**. For example:
  - User asks: "Check the weather at Tiananmen" -> the model should first obtain Tiananmen's coordinates via `location-weather`, then pass `--name "Tiananmen"` when calling this skill.
  - User asks: "What is the weather like at Peking University tomorrow?" -> the model passes `--name "Peking University"`.
- The alias **does not affect the weather query result**; it is only used to label the coordinate with a friendly name in the CSV for subsequent data analysis and identification.
- If the model does not know the common name for a coordinate, **there is no need to pass `--name`**; the script will automatically use the reverse-geocoded result.

## Notes
- The `--location` parameter **must be latitude and longitude**; city names are not supported.
- The `--name` parameter can accept a place name (alias); it is used only for CSV recording and does not affect the query.
- Place names are obtained via reverse geocoding and are not accurate to the building level.
- Historical weather data has an approximately 5-day delay (ERA5 update cycle).
- CSV files use append mode; each query adds a new row.
- **The input time defaults to Beijing Time (BJT, UTC+8)**; the API automatically converts internally.
- Latitude and longitude are kept to 4 decimal places in both output and CSV.
- The model should decide whether to pass `--name` based on the user's question.