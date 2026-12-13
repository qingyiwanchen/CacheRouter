---
name: hotel-finder
description: Search hotels in a city with optional price and rating filters. Keywords: 酒店 住宿 预订 房价 民宿.
---

# hotel-finder

## Function
Search hotels in a city with optional price and rating filters..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --city | str | Yes | City to search, e.g. Hangzhou |
| --max-price | float | No | Maximum price per night |

## Usage Example
python scripts/hotel_finder.py --city <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "hotel-finder", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
