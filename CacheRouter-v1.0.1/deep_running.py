#!/usr/bin/env python3
"""
deep_running.py - Debug launch script
Used for quick testing of mcp_deepseek_client.py, with parameters preset at the top of the file.
Simply modify INITIAL_QUERY and MAX_ROUNDS below, then run: python deep_running.py.
"""

import sys
import subprocess
from pathlib import Path
from common_functions import (
    get_city_time,
)

# ========== Debug parameters (edit manually) ==========
# Preset initial question; leave empty to wait for user input

INITIAL_QUERY = ("")

# INITIAL_QUERY = ("Call the code-runner tool to run the code './coding_test/test1.py'.")
# INITIAL_QUERY = ("Call the code-runner tool to run 'python ./coding_test/test2.py --title \"Report\" --body content1 content2 content3 --footer \"Closing\" --output \"./coding_test/out2.txt\"'.")
# INITIAL_QUERY = ("Call the code-runner tool to run 'bash ./coding_test/test3.sh'.")



# INITIAL_QUERY = ("Call the code-runner tool to compute sin(-i).")
# INITIAL_QUERY = ("Call the code-runner tool to compute sin(-i), saving the code to ./coding_test.")


# INITIAL_QUERY = ("""Please use the code-runner tool to write a Shell script to ./coding_test/run_test2.sh whose function is to run ./coding_test/test2.py and forward all arguments.

# Script requirements:
# 1. The script is located at ./coding_test/run_test2.sh.
# 2. It can automatically switch to the directory where the script resides (i.e. ./coding_test/), ensuring that the relative path of test2.py can be resolved correctly.
# 3. Execute `python test2.py \"$@\"`, forwarding all passed arguments unchanged to test2.py.
# 4. The first line of the script is `#!/bin/bash`.
# 5. If the file already exists, allow overwriting (use --force).

# Please complete this task with the code-runner call parameters, in the following format:
# {
#   \"path\": \"./coding_test/run_test2.sh\",
#   \"code\": \"#!/bin/bash\\ncd \\\"$(dirname \\\"${BASH_SOURCE[0]}\\\")\\\" || exit\\npython test2.py \\\"$@\\\"\",
#   \"timeout\": 10,
#   \"force\": true
# }""")

# INITIAL_QUERY = ("""Help me use the skill-builder tool to generate a Skill whose function is to run ./coding_test/test2.py.
# Requirements:
# 1. Encapsulate it as a function run_test2, preserving all original script parameters: title (string), body (list of strings), footer (string), output (string, default ./coding_test/out2.txt).
# 2. Do not modify the original test2.py file; implement it by calling the original script via subprocess.
# 3. The function must automatically locate coding_test/test2.py under the project root directory; do not hardcode absolute paths.
# 4. Return results in a friendly way: on success return ✅ Document generated successfully! + stdout content; on failure return ❌ Generation failed: + stderr content.
# 5. Persist it under the other skill package; use run_test2 as the function name.

# Please generate the persisted code directly and call builder.py.""")


# INITIAL_QUERY = ("""Help me use the skill-builder tool to generate a Skill whose function is to run ./coding_test/test2.py.

# This Skill's function name is run_test2, and its parameters must match those of test2.py:
# - title: string, the title
# - body: list of strings, body content (multiple words)
# - footer: string, the footer
# - output: string, output file path, default \"./coding_test/out2.txt\"

# Implementation:
# - Inside the function, call test2.py via subprocess and pass the arguments through.
# - The path to test2.py relative to the project root is coding_test/test2.py.
# - Use Path(__file__).resolve().parents[4] to locate the project root.
# - Do not read the contents of test2.py; just wrap it.

# Returned result:
# - On success: return ✅ Document generated successfully! + stdout content
# - On failure: return ❌ Generation failed: + stderr content

# Persist it under the computer-program package.""")


# INITIAL_QUERY = ("Call the tool run-test2 with any parameters")

# INITIAL_QUERY = ("""Help me use the skill-builder tool to generate a Skill whose function is to run bash ./coding_test/test3.sh.

# Specific requirements:
# - Skill function name: `run_test3` (no parameters)
# - Implementation:
#   - Use `subprocess.run` to execute `bash ./coding_test/test3.sh`.
#   - Use Path(__file__).resolve().parents[4] to locate the project root).
#   - Use `capture_output=True, text=True` to capture output.
#   - Do not read the contents of test3.sh; call it directly.
# - Returned result:
#   - Success (return code 0): return `\"✅ Document generated successfully!\\n\" + stdout`
#   - Failure: return `\"❌ Generation failed:\\n\" + stderr`
# - Persist it under computer-program""")

# INITIAL_QUERY = ("Call the tool run-test3")
# INITIAL_QUERY = ("hi")
# INITIAL_QUERY = ("Use the file-operator tool to delete the file './coding_test/test3 - copy.sh'")
# INITIAL_QUERY = ("Write 'Hello teacher' and save it to './coding_test/hello_teacher.txt'")
# INITIAL_QUERY = ("Call the tool: use the code-runner tool to write 'Hello teacher' and save it to './coding_test/hello_teacher.txt'")

INITIAL_QUERY = ("Check tomorrow's weather")


# ---------- Session persistence ----------
# Leave empty to auto-generate a new ID; set a specific ID to resume a historical session
SESSION_ID = ""   # e.g. "session_20260718_140525"
# SESSION_ID = "session_20260718_140525"

MAX_ROUNDS = 70                         # Maximum dialogue rounds; 0 means no limit
# ---------- Skill packages loaded by the gateway ----------
# None       -> load all packages (no --packages flag)
# ["base"]   -> only load the specified packages
# [] or 0    -> load no packages (pass --packages "")
#PACKAGES_MCP = ["base", "geography", "computer-program", "other"]
PACKAGES_MCP = ["computer-program", "geography", "base", "energy-preserving-method", "other", "test", "test2", "test-new"]
PACKAGES_AGENT = ["computer-program", "geography", "energy-preserving-method", "base"]

# ---------- Skill packages available to the main model ----------
# None       -> unrestricted; main model may use all tools loaded by the gateway
# ["base"]   -> only allow tools from the specified packages
# [] or 0    -> disallow any tools (empty list)
#PACKAGES_AGENT = ["base"]

# ===========================================

datetime_now = ''
# Automatically prepend the current time (with timezone label; no parentheses)
_time_label, _time_str = get_city_time('beijing')   # change the city here for other timezones
# e.g. Current time: Beijing Time 2026-07-17 08:17:51. Use this time as reference
# Note: word followed by space, punctuation followed by space.
datetime_now = f'Current time: {_time_label} {_time_str}.'
INITIAL_QUERY = (datetime_now + ' ' + INITIAL_QUERY) if INITIAL_QUERY else ""

# Project root directory
BASE_DIR = Path(__file__).resolve().parent
CLIENT_SCRIPT = BASE_DIR / "mcp_deepseek_client.py"

# Build the launch command
cmd = [sys.executable, str(CLIENT_SCRIPT)]

# ---- Handle SESSION_ID ----
if SESSION_ID and SESSION_ID.strip():
    cmd.extend(["--session-id", SESSION_ID.strip()])

# ---- Handle PACKAGES_MCP ----
if PACKAGES_MCP is None:
    # None: no --packages flag → gateway loads ALL packages
    pass
elif isinstance(PACKAGES_MCP, (list, tuple)):
    if len(PACKAGES_MCP) == 0:
        cmd.extend(["--packages", ""])   # []: empty string → load NO packages
    else:
        cmd.extend(["--packages", ",".join(PACKAGES_MCP)])  # ["a","b"]: only those
elif PACKAGES_MCP == 0:
    # 0: same as [] → load no packages
    cmd.extend(["--packages", ""])
else:
    cmd.extend(["--packages", str(PACKAGES_MCP)])

# ---- Handle PACKAGES_AGENT ----
if PACKAGES_AGENT is None:
    # None: no --packages-agent flag → main model unrestricted, sees ALL tools
    pass
elif isinstance(PACKAGES_AGENT, (list, tuple)):
    if len(PACKAGES_AGENT) == 0:
        cmd.extend(["--packages-agent", ""])   # []: empty string → no tools allowed
    else:
        cmd.extend(["--packages-agent", ",".join(PACKAGES_AGENT)])  # ["a","b"]: only those
elif PACKAGES_AGENT == 0:
    # 0: same as [] → no tools
    cmd.extend(["--packages-agent", ""])
else:
    cmd.extend(["--packages-agent", str(PACKAGES_AGENT)])

# Handle other parameters
if INITIAL_QUERY:
    cmd.extend(["--initial-query", INITIAL_QUERY])
if MAX_ROUNDS:
    cmd.extend(["--max-rounds", str(MAX_ROUNDS)])

# Print the command for confirmation
print(f"[deep_running.py] Executing command: {' '.join(cmd)}")

# Launch the subprocess
try:
    proc = subprocess.run(cmd, stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr)
    sys.exit(proc.returncode)
except KeyboardInterrupt:
    print("\n[deep_running.py] Interrupted by user, exiting")
    sys.exit(0)
except Exception as e:
    print(f"[deep_running.py] Launch failed: {e}")
    sys.exit(1)
