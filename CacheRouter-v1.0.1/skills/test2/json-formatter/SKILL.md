---
name: json-formatter
description: Pretty-print, validate and fix JSON text into readable indented form. Keywords: JSON 格式化 校验 美化 数据.
---

# json-formatter

## Function
Pretty-print, validate and fix JSON text into readable indented form..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --input-json | str | Yes | Raw JSON text |
| --indent | int | No | Indent width for pretty printing |

## Usage Example
python scripts/json_formatter.py --input-json <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "json-formatter", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
