---
name: recipe-finder
description: Find cooking recipes by ingredients or dish name, with steps. Keywords: 菜谱 食谱 做饭 料理 食材.
---

# recipe-finder

## Function
Find cooking recipes by ingredients or dish name, with steps..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --ingredients | str | Yes | Comma-separated ingredients you have |
| --cuisine | str | No | Preferred cuisine, e.g. sichuan / italian |

## Usage Example
python scripts/recipe_finder.py --ingredients <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "recipe-finder", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
