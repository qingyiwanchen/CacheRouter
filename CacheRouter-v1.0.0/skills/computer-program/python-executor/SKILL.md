---
name: python-executor
description: Sandboxed Python executor. For temporary calculations, network requests, temporary file operations (limited to /tmp and ./temp/). System commands, system directory access, eval/exec are forbidden. 30-second timeout. Presets common libraries (datetime, json, re, requests, etc.). Fallback call when no dedicated Skill exists; if frequently used, it can be persisted to the other package.
---

# Invocation
python scripts/executor.py --code "<Python code>" [--timeout seconds] [--input JSON]

# Parameter Description
| Parameter | Type | Required | Default | Description |
|----------|------|----------|--------|-------------|
| --code | String | Yes | - | Python code to execute |
| --timeout | Integer | No | 30 | Timeout in seconds (maximum 60) |
| --input | JSON | No | {} | Data injected into the __input__ variable |

# Example: Query the web (using urllib)
python scripts/executor.py --code "import urllib.request; print(urllib.request.urlopen('https://httpbin.org/ip', timeout=10).read().decode())"

# Example: Query the web (using requests, if installed)
python scripts/executor.py --code "import requests; print(requests.get('https://httpbin.org/ip').json())"

# Example: Write a temporary file
python scripts/executor.py --code "open('/tmp/test.txt','w').write('hello'); print(open('/tmp/test.txt').read())"

# Example: Get the current Beijing time (with timezone)
python scripts/executor.py --code "import datetime, zoneinfo; now=datetime.datetime.now(zoneinfo.ZoneInfo('Asia/Shanghai')); print(now.strftime('%Y-%m-%d %H:%M:%S'))"

# Example: Call OpenStreetMap geocoding
python scripts/executor.py --code "import urllib.request,json; url='https://nominatim.openstreetmap.org/search?q=Beijing+Tiananmen&format=json'; print(urllib.request.urlopen(url, timeout=10).read().decode())"

# Example: View the project directory structure (safe path, will not error)
python scripts/executor.py --code "import os; print([f for f in os.listdir('.') if not f.startswith('.')])"

# Example: View the skills directory (safe path)
python scripts/executor.py --code "import os; print(os.listdir('./skills') if os.path.exists('./skills') else 'skills directory does not exist')"

# Example: Word frequency count
python scripts/executor.py --code "from collections import Counter; text='hello world hello python'; print(Counter(text.split()))"

# Example: Pass external data
python scripts/executor.py --code "print(__input__['name'])" --input '{"name": "John"}'