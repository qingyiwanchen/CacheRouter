---
name: csv-converter
description: Parse CSV text and convert it into a table or JSON records. Keywords: CSV 表格 转换 逗号分隔 数据.
---

# csv-converter

## Function
Parse CSV text and convert it into a table or JSON records..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --input-text | str | Yes | CSV text content |
| --delimiter | str | No | Delimiter character, default comma |

## Usage Example
python scripts/csv_converter.py --input-text <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "csv-converter", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
