---
name: currency-converter
description: Convert an amount from one currency to another at the latest exchange rates. Keywords: 货币换算 兑换 汇率转换 金额.
---

# currency-converter

## Function
Convert an amount from one currency to another at the latest exchange rates..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --amount | float | Yes | Amount to convert |
| --src | str | No | Source currency code, e.g. USD |
| --dst | str | No | Target currency code, e.g. CNY |

## Usage Example
python scripts/currency_converter.py --amount <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "currency-converter", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
