---
name: distance-calculator
description: Compute the great-circle distance in kilometers between two coordinates. Keywords: 距离 经纬度 两地 公里 测距.
---

# distance-calculator

## Function
Compute the great-circle distance in kilometers between two coordinates..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --lat1 | float | Yes | Latitude of point 1 |
| --lon1 | float | Yes | Longitude of point 1 |
| --lat2 | float | Yes | Latitude of point 2 |
| --lon2 | float | Yes | Longitude of point 2 |

## Usage Example
python scripts/distance_calculator.py --lat1 <value> --lon1 <value> --lat2 <value> --lon2 <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "distance-calculator", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
