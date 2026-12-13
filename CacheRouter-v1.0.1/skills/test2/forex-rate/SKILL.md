---
name: forex-rate
description: Query live foreign exchange rates between currency pairs such as USD/CNY. Keywords: 外汇 汇率 换汇 牌价 货币对.
---

# forex-rate

## Function
Query live foreign exchange rates between currency pairs such as USD/CNY..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --pair | str | Yes | Currency pair, e.g. USD/CNY or EUR/USD |

## Usage Example
python scripts/forex_rate.py --pair <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "forex-rate", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
