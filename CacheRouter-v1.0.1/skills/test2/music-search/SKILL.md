---
name: music-search
description: Search for songs, artists and albums by keyword. Keywords: 音乐 歌曲 歌手 专辑 歌词.
---

# music-search

## Function
Search for songs, artists and albums by keyword..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --keyword | str | Yes | Search keyword, e.g. song or artist name |

## Usage Example
python scripts/music_search.py --keyword <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "music-search", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
