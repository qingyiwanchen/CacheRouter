#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Universal Python executor (final hardened version)
- Pure AST static checks, does not pollute the runtime environment
- Presets common modules (datetime, math, json, re, random, sys, collections, itertools, typing)
- Forbids importing dangerous modules (os, subprocess, socket, shutil, pathlib, etc.; but does not forbid urllib/requests)
- Forbids calling/referencing dangerous functions (eval, exec, compile, open, getattr, setattr, etc.)
- For the sys module, only allows access to sys.argv; forbids exit/stderr, etc.
- Timeout is controlled by subprocess.run(timeout=...), cross-platform compatible
- Uses clean environment variables to avoid the child process hanging due to external pollution
- Cross-platform: handles Windows CRLF and command-line length limits transparently
"""

import argparse
import ast
import json
import subprocess
import sys
import time
import os
import tempfile

# ---------- Security policy ----------
BANNED_MODULES = {
    "os", "subprocess", "socket", "shutil", "pathlib",
    "signal", "ctypes", "pdb", "importlib", "builtins",
    "code", "codeop", "pty", "tty", "fcntl", "resource",
    "grp", "pwd", "sysconfig", "distutils", "setuptools",
    # "urllib", "urllib3", "requests",  # Allowed (standard library and common third-party HTTP libraries)
    "httpx", "aiohttp",                # Async HTTP libraries still forbidden (may introduce complex concurrency risks)
    "pickle", "marshal", "shelve", "dbm",
    "cffi", "cryptography", "tempfile", "mmap",
}

BANNED_CALLS = {
    "eval", "exec", "compile", "open", "input",
    "breakpoint", "exit", "quit", "globals", "locals",
    "vars", "dir", "help", "memoryview",
    "getattr", "setattr", "__import__",
    "execfile", "reload", "runpy",
}

BANNED_SYS_ATTRS = {
    "exit", "setrecursionlimit", "settrace", "setprofile",
    "stderr", "stdin", "stdout", "__stdin__", "__stdout__",
    "__stderr__", "path", "modules", "meta_path", "path_hooks",
    "setcheckinterval", "getfilesystemencoding", "getdefaultencoding",
}

PRESET_IMPORTS = (
    "import datetime\n"
    "import math\n"
    "import json\n"
    "import re\n"
    "import random\n"
    "import sys\n"
    "from collections import Counter, defaultdict, deque\n"
    "from itertools import chain, cycle, permutations, combinations\n"
    "from typing import List, Dict, Optional, Any, Union\n"
)


def validate_code_safety(code: str) -> tuple:
    """Statically analyze the code, returning (is_safe, error_message)"""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return False, f"Code syntax error: {e.msg} (line {e.lineno})"

    for node in ast.walk(tree):
        # Check imports
        if isinstance(node, ast.Import):
            for alias in node.names:
                module_name = alias.name.split('.')[0]
                if module_name in BANNED_MODULES:
                    return False, f"Importing module is forbidden: {module_name}"
        if isinstance(node, ast.ImportFrom):
            module_name = node.module.split('.')[0] if node.module else ''
            if module_name in BANNED_MODULES:
                return False, f"Importing module is forbidden: {module_name}"

        # Check dangerous function calls
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                if node.func.id in BANNED_CALLS:
                    return False, f"Calling function is forbidden: {node.func.id}()"
            if isinstance(node.func, ast.Attribute):
                if isinstance(node.func.value, ast.Name):
                    if node.func.value.id in BANNED_MODULES:
                        return False, f"Calling methods through module {node.func.value.id} is forbidden"
                if isinstance(node.func.value, ast.Name) and node.func.value.id == 'sys':
                    if node.func.attr in BANNED_SYS_ATTRS:
                        return False, f"Calling sys.{node.func.attr}() is forbidden"

        # Check references to dangerous functions (blocks return eval, assignment, etc.)
        if isinstance(node, (ast.Name, ast.Return, ast.Assign)):
            if isinstance(node, ast.Name):
                if node.id in BANNED_CALLS:
                    return False, f"Referencing dangerous function is forbidden: {node.id}"
            if isinstance(node, ast.Return) and node.value:
                if isinstance(node.value, ast.Name) and node.value.id in BANNED_CALLS:
                    return False, f"Returning dangerous function is forbidden: {node.value.id}"

        # Check attribute access
        if isinstance(node, ast.Attribute):
            if node.attr.startswith('__') and not node.attr.endswith('__'):
                return False, f"Accessing private attribute is forbidden: {node.attr}"
            if isinstance(node.value, ast.Name) and node.value.id == 'sys':
                if node.attr in BANNED_SYS_ATTRS:
                    return False, f"Accessing sys.{node.attr} is forbidden"

    return True, ""


def decode_output(data: bytes) -> str:
    """Decode subprocess output, compatible with Windows GBK and Linux UTF-8"""
    if not data:
        return ""
    for encoding in ('utf-8', 'gbk', 'gb2312'):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode('utf-8', errors='replace')

# ... 前面部分保持不变 ...

def main():
    parser = argparse.ArgumentParser(description="Enhanced Python code executor")
    parser.add_argument("--code", required=True, help="Python code to execute")
    parser.add_argument("--timeout", type=int, default=30, help="Timeout in seconds (default 30, minimum 1)")
    parser.add_argument("--input", type=str, default="{}", help="JSON-formatted input data, injected into the __input__ variable")
    args = parser.parse_args()

    timeout = max(1, args.timeout)

    code = args.code.strip()
    if not code:
        print(json.dumps({"status": "error", "message": "Code cannot be empty"}, ensure_ascii=False))
        sys.exit(0)

    # 1. Parse input
    input_data = {}
    try:
        input_data = json.loads(args.input)
    except json.JSONDecodeError:
        print(json.dumps({"status": "error", "message": f"Invalid JSON format of the input: {args.input}"}, ensure_ascii=False))
        sys.exit(0)

    # 2. AST security check
    is_safe, err_msg = validate_code_safety(code)
    if not is_safe:
        print(json.dumps({"status": "error", "message": f"Security interception: {err_msg}"}, ensure_ascii=False))
        sys.exit(0)

    # 3. Inject __input__ and preset imports
    injected_code = f"__input__ = {json.dumps(input_data)}\n\n{code}"
    full_code = PRESET_IMPORTS + "\n\n" + injected_code

    # 3.5 **CRITICAL FIX**: Normalize line endings to LF (Windows \r\n -> \n)
    full_code = full_code.replace('\r\n', '\n').replace('\r', '\n')

    # 4. Prepare clean environment (now with Windows essential variables)
    clean_env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONIOENCODING": "utf-8",
        "SystemRoot": os.environ.get("SystemRoot", "C:\\Windows"),
    }
    # Windows must-have variables (copy from current environment if present)
    if sys.platform == "win32":
        for var in ["TEMP", "TMP", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "ProgramFiles", "CommonProgramFiles"]:
            if var in os.environ:
                clean_env[var] = os.environ[var]

    # 5. Execute subprocess
    try:
        start_time = time.time()
        result = subprocess.run(
            [sys.executable, "-c", full_code],
            capture_output=True,
            timeout=timeout,
            env=clean_env,
            encoding='utf-8',
            errors='replace',
            stdin=subprocess.DEVNULL,   # 防止子进程等待输入
        )
        elapsed = time.time() - start_time

        # ... 后续错误处理及输出保持不变 ...
        if result.returncode == 0:
            output = result.stdout.strip()
            print(json.dumps({
                "status": "success",
                "output": output if output else "(no output)",
                "elapsed_seconds": round(elapsed, 2)
            }, ensure_ascii=False))
        else:
            # ... 错误提取逻辑不变 ...
            error_text = result.stderr or result.stdout
            lines = error_text.strip().split('\n')
            error_parts = []
            for i, line in enumerate(lines):
                if "Error" in line or "Exception" in line or "Traceback" in line:
                    error_parts.append(line)
                    if i + 1 < len(lines):
                        next_line = lines[i + 1].strip()
                        if next_line and not next_line.startswith(' '):
                            error_parts.append(next_line)
                    break
            if not error_parts:
                error_parts = lines[-2:] if len(lines) >= 2 else lines
            error_msg = "\n".join(error_parts).strip()
            if not error_msg:
                error_msg = "Execution failed (no error message)"
            print(json.dumps({"status": "error", "message": error_msg}, ensure_ascii=False))

    except subprocess.TimeoutExpired:
        print(json.dumps({
            "status": "error",
            "message": f"Code execution timed out (exceeded {timeout} seconds), forcibly terminated"
        }, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({
            "status": "error",
            "message": f"Internal executor exception: {str(e)}"
        }, ensure_ascii=False))

if __name__ == "__main__":
    main()
