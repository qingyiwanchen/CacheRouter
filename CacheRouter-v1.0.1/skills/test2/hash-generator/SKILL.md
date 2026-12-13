---
name: hash-generator
description: Compute hash digests (MD5, SHA-1, SHA-256) of a text string. Keywords: 哈希 MD5 SHA 校验 指纹.
---

# hash-generator

## Function
Compute hash digests (MD5, SHA-1, SHA-256) of a text string..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --text | str | Yes | Text to hash |
| --algorithm | str | No | Hash algorithm: md5 / sha1 / sha256 |

## Usage Example
python scripts/hash_generator.py --text <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "hash-generator", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
