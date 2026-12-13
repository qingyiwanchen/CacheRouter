---
name: stock-quote
description: Query real-time stock quotes for listed companies: current price, daily change, volume and turnover. Keywords: 股票 股价 行情 报价 大盘 证券 实时价格.
---

# stock-quote

## Function
Query real-time stock quotes for listed companies: current price, daily change, volume and turnover..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --symbol | str | Yes | Stock ticker symbol, e.g. AAPL or 600519 |
| --market | str | No | Market or venue, e.g. US / CN / HK |

## Usage Example
python scripts/stock_quote.py --symbol <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "stock-quote", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
