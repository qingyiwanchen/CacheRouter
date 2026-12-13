---
name: spellchecker
description: Check spelling and grammar, suggesting corrections for typos. Keywords: 拼写检查 纠错 错别字 语法.
---

# spellchecker

## Function
Check spelling and grammar, suggesting corrections for typos..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --text | str | Yes | Text to check |

## Usage Example
python scripts/spellchecker.py --text <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "spellchecker", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
