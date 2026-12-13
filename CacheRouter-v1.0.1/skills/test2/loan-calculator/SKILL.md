---
name: loan-calculator
description: Calculate monthly payment and total interest for a personal or car loan. Keywords: 贷款 月供 利息 借贷 分期.
---

# loan-calculator

## Function
Calculate monthly payment and total interest for a personal or car loan..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --principal | float | Yes | Loan principal amount |
| --annual-rate | float | No | Annual interest rate in percent |
| --months | int | No | Loan term in months |

## Usage Example
python scripts/loan_calculator.py --principal <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "loan-calculator", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
