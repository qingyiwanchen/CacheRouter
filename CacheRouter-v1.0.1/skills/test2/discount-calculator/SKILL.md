---
name: discount-calculator
description: Compute the final price after applying a percentage discount to an item. Keywords: 折扣 优惠 折后价 打折 促销.
---

# discount-calculator

## Function
Compute the final price after applying a percentage discount to an item..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --original-price | float | Yes | Original price of the item |
| --discount-percent | float | No | Discount percentage, e.g. 20 |

## Usage Example
python scripts/discount_calculator.py --original-price <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "discount-calculator", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
