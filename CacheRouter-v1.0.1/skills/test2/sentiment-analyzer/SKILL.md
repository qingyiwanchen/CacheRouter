---
name: sentiment-analyzer
description: Analyze the sentiment polarity (positive / neutral / negative) of a text. Keywords: 情感分析 情绪 正负面 评价 舆情.
---

# sentiment-analyzer

## Function
Analyze the sentiment polarity (positive / neutral / negative) of a text..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --text | str | Yes | Text to analyze |

## Usage Example
python scripts/sentiment_analyzer.py --text <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "sentiment-analyzer", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
