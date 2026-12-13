---
name: crypto-price
description: Query cryptocurrency prices and 24-hour change for coins like BTC and ETH. Keywords: 加密货币 比特币 以太坊 币价 行情.
---

# crypto-price

## Function
Query cryptocurrency prices and 24-hour change for coins like BTC and ETH..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --coin | str | Yes | Coin symbol or name, e.g. BTC / ETH / DOGE |

## Usage Example
python scripts/crypto_price.py --coin <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "crypto-price", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
