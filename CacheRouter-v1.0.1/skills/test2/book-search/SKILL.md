---
name: book-search
description: Search books by title, author or ISBN and return basic info. Keywords: 图书 书籍 书评 ISBN 小说.
---

# book-search

## Function
Search books by title, author or ISBN and return basic info..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --keyword | str | Yes | Title, author or ISBN keyword |

## Usage Example
python scripts/book_search.py --keyword <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "book-search", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
