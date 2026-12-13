---
name: tip-calculator
description: Calculate tip amount and per-person split for a restaurant bill. Keywords: 小费 账单 分摊 餐厅 结账.
---

# tip-calculator

## Function
Calculate tip amount and per-person split for a restaurant bill..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --bill | float | Yes | Total bill amount |
| --tip-percent | float | No | Tip percentage, e.g. 15 |
| --persons | int | No | Number of people to split between |

## Usage Example
python scripts/tip_calculator.py --bill <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "tip-calculator", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
