---
name: calorie-calculator
description: Estimate daily calorie needs from weight, height, age and activity level. Keywords: 卡路里 热量 代谢 减脂 饮食.
---

# calorie-calculator

## Function
Estimate daily calorie needs from weight, height, age and activity level..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --weight-kg | float | Yes | Weight in kilograms |
| --age | int | No | Age in years |
| --activity | str | No | Activity level: sedentary / light / moderate / active |

## Usage Example
python scripts/calorie_calculator.py --weight-kg <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "calorie-calculator", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
