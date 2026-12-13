---
name: text-summarizer
description: Summarize a long passage into concise key points. Keywords: 摘要 总结 概括 提炼 要点.
---

# text-summarizer

## Function
Summarize a long passage into concise key points..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --text | str | Yes | Long text to summarize |
| --max-words | int | No | Target summary length in words |

## Usage Example
python scripts/text_summarizer.py --text <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "text-summarizer", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
