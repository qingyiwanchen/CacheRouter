---
name: code-runner
description: |
  Write code to a specified path and execute it, supporting Python (.py) and Shell scripts (.sh, .bash, .csh, .zsh). Returns stdout/stderr and exit code. A successful execution (returncode=0) means the code has finished running, but whether the task is complete depends on the user's original question -- if the user only asked to run the script, the task ends; if further processing is needed based on the result, continue with subsequent steps. Security restriction: writing is limited to ./skills/other/, ./temp/, ./generated/, /tmp/; execution is limited to whitelisted paths within the project.
---

# code-runner

## Description
This skill is used to **write code to a file and execute it**, supporting Python and Shell scripts. It is a complement to `python-executor` (sandboxed version), suitable for scenarios that require persisting and running scripts.

## Applicable Scenarios
- Save model-generated code to a local path and immediately run it for verification
- Run data processing scripts under `rag_projects/`
- Run temporary test scripts under `skills/`
- Execute `.sh`, `.csh`, and other Shell scripts
- Code preview and debugging before using `skill-builder`

## Input Parameters
| Parameter | Type | Required | Description |
|----------|------|----------|-------------|
| --path | String | Yes | Target file path (supports relative paths, e.g. `./temp/test.py`) |
| --code | String | No | Code content to write (if not provided, only the existing file is executed) |
| --args | String | No | Arguments to pass to the script (space-separated, e.g. `--name hello`) |
| --timeout | Integer | No | Timeout in seconds (default 30) |
| --force | Flag | No | Overwrite an existing file |

## Usage Examples

# Write and run a Python script
python scripts/code_runner.py \
  --path "./generated/fetch_weather.py" \
  --code "import requests; print(requests.get('https://api.open-meteo.com').status_code)" \
  --args "--city Beijing"

# Only run an existing Shell script
python scripts/code_runner.py --path "./temp/test.csh"

# Run a Python script with arguments
python scripts/code_runner.py --path "./coding_test/test1.py" --args "hello world"