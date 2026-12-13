---
name: qr-code-generator
description: Generate a QR code image file for arbitrary text or URL content. Keywords: 二维码 生成 扫码 链接.
---

# qr-code-generator

## Function
Generate a QR code image file for arbitrary text or URL content..

> Scale-test placeholder skill (CacheRouter routing-scale experiments). Returns a deterministic simulated result; never touches the network or filesystem.

## Input Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| --content | str | Yes | Content to encode into the QR code |
| --size | int | No | Image size in pixels |

## Usage Example
python scripts/qr_code_generator.py --content <value>

## Output Format
```json
{ "status": "success", "result": { "skill": "qr-code-generator", "note": "...", "echo": {...} } }
```

## Notes
- Placeholder for routing experiments; use real equivalents in production.
- Do not call repeatedly: one call answers the request intent.
