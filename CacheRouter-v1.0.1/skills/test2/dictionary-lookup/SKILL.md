---
name: dictionary-lookup
description: Look up word definitions, synonyms, antonyms and usage examples. Keywords: 词典 查词 释义 单词 同义词.
---

# dictionary-lookup

## Function
Look up word definitions, synonyms, antonyms and usage examples..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --word | str | Yes | Word or phrase to look up |

## Usage Example
python scripts/dictionary_lookup.py --word <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "dictionary-lookup", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
