---
name: movie-info
description: Get movie details, ratings, cast and showtimes for a title. Keywords: 电影 影评 评分 票房 上映.
---

# movie-info

## Function
Get movie details, ratings, cast and showtimes for a title..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --title | str | Yes | Movie title |

## Usage Example
python scripts/movie_info.py --title <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "movie-info", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
