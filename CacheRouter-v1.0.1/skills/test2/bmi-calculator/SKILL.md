---
name: bmi-calculator
description: Compute Body Mass Index from height and weight, with the weight category. Keywords: BMI 体质指数 身高 体重 健康指数.
---

# bmi-calculator

## Function
Compute Body Mass Index from height and weight, with the weight category..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --height-cm | float | Yes | Height in centimeters |
| --weight-kg | float | Yes | Weight in kilograms |

## Usage Example
python scripts/bmi_calculator.py --height-cm <value> --weight-kg <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "bmi-calculator", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
