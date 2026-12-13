---
name: tax-calculator
description: Estimate personal income tax for a given annual income and region. Keywords: 个税 所得税 税务 报税 年收入.
---

# tax-calculator

## Function
Estimate personal income tax for a given annual income and region..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --income | float | Yes | Annual income before tax |
| --region | str | No | Region / tax rules, e.g. CN-US |

## Usage Example
python scripts/tax_calculator.py --income <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "tax-calculator", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
