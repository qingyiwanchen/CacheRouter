---
name: flight-status
description: Query the real-time status of a flight by flight number and date. Keywords: 航班 动态 延误 机场 起降.
---

# flight-status

## Function
Query the real-time status of a flight by flight number and date..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --flight-number | str | Yes | Flight number, e.g. CA1831 |
| --date | str | No | Flight date, e.g. 2026-09-06 |

## Usage Example
python scripts/flight_status.py --flight-number <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "flight-status", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
