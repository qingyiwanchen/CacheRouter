---
name: regex-tester
description: Test a regular expression against sample text and report matches and groups. Keywords: 正则 匹配 测试 表达式 regex.
---

# regex-tester

## Function
Test a regular expression against sample text and report matches and groups..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --pattern | str | Yes | Regular expression pattern |
| --test-string | str | Yes | Sample text to test against |

## Usage Example
python scripts/regex_tester.py --pattern <value> --test-string <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "regex-tester", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
