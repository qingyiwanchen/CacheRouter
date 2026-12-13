---
name: timezone-converter
description: Convert a local time between two cities or time zones. Keywords: 时区 时间换算 世界时钟 两地时间.
---

# timezone-converter

## Function
Convert a local time between two cities or time zones..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --src-city | str | Yes | Source city or time zone, e.g. Beijing |
| --dst-city | str | Yes | Destination city or time zone, e.g. New_York |
| --time | str | No | Local time in the source, e.g. 2026-09-06 09:00 |

## Usage Example
python scripts/timezone_converter.py --src-city <value> --dst-city <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "timezone-converter", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
