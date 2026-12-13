---
name: language-detector
description: Detect which language a given text is written in. Keywords: 语言检测 语种识别 识别语言.
---

# language-detector

## Function
Detect which language a given text is written in..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --text | str | Yes | Text whose language should be detected |

## Usage Example
python scripts/language_detector.py --text <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "language-detector", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
