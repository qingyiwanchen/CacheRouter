---
name: mortgage-calculator
description: Compute monthly mortgage payments for a home loan given rate and term. Keywords: 房贷 按揭 月供 房价 利率.
---

# mortgage-calculator

## Function
Compute monthly mortgage payments for a home loan given rate and term..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --principal | float | Yes | Loan principal (home price minus down payment) |
| --annual-rate | float | No | Annual mortgage rate in percent |
| --years | int | No | Loan term in years |

## Usage Example
python scripts/mortgage_calculator.py --principal <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "mortgage-calculator", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
