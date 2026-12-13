---
name: password-generator
description: Generate a strong random password with configurable length and charset. Keywords: 密码 生成 随机 安全 口令.
---

# password-generator

## Function
Generate a strong random password with configurable length and charset..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --length | int | No | Password length |
| --mode | str | No | Charset mode: strong / letters / digits |

## Usage Example
python scripts/password_generator.py 

## Output Format
```json
{ "status": "success", "result": { "skill": "password-generator", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
