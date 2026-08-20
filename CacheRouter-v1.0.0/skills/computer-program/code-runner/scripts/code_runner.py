#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
General-purpose code writer + executor (gateway-level, no sandbox restrictions)
Supports:
1. Writing code to a specified path (supports .py / .sh / .bash / .csh / .zsh)
2. Executing scripts at a specified path
3. Returning stdout/stderr / returncode
4. Preventing path traversal, only allowing whitelisted directories
5. Supporting --force to overwrite existing files
6. Using shlex to safely split arguments
7. Limiting the maximum code length (1MB)
8. Returning a note field to hint the LLM about subsequent decisions
"""

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path


def find_project_root() -> Path:
    """Search upward from the current file's location until a directory containing gateway_server.py is found"""
    current = Path(__file__).resolve().parent
    for parent in [current] + list(current.parents):
        if (parent / "gateway_server.py").exists():
            return parent
    # Fallback: if not found, return the great-great-grandparent of the current directory
    # return current.parent.parent.parent.parent
    return Path(__file__).resolve().parents[4]


BASE_DIR = find_project_root()

# Security whitelist: writing is only allowed in these directories
ALLOWED_WRITE_DIRS = [
    BASE_DIR / "skills" / "other",
    BASE_DIR / "temp",
    BASE_DIR / "generated",
    BASE_DIR / "coding_test",
    Path("/tmp"),
]

# Security whitelist: execution is only allowed in these directories
ALLOWED_READ_DIRS = [
    BASE_DIR / "skills",
    BASE_DIR / "rag_projects",
    BASE_DIR / "temp",
    BASE_DIR / "generated",
    BASE_DIR / "coding_test",
    Path("/tmp"),
]

# Upper limit of code length (1MB)
MAX_CODE_LENGTH = 1024 * 1024

# Supported file types and their interpreters
SHELL_MAP = {
    '.py': sys.executable,
    '.sh': '/bin/bash',
    '.bash': '/bin/bash',
    '.csh': '/bin/csh',
    '.zsh': '/bin/zsh',
}
ALLOWED_EXTENSIONS = set(SHELL_MAP.keys())


def is_path_allowed(target_path: Path, allowed_dirs: list) -> bool:
    """Check whether the target path is under a whitelisted directory"""
    try:
        target_abs = target_path.resolve()
        for base in allowed_dirs:
            base_abs = base.resolve()
            # Allow the directory itself or anywhere under its tree
            if target_abs == base_abs or base_abs in target_abs.parents:
                return True
        return False
    except Exception:
        return False


def main():
    parser = argparse.ArgumentParser(description="Write and execute code at a specified path")
    parser.add_argument(
        "--path",
        required=True,
        help="Target file path (absolute or relative), e.g. ./temp/test.py or /tmp/script.sh"
    )
    parser.add_argument(
        "--code",
        default="",
        help="Code content to write (if not provided, only the existing file is executed)"
    )
    parser.add_argument(
        "--args",
        default="",
        help="Arguments to pass to the script (in string form, e.g. '--name hello --count 5')"
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="Execution timeout in seconds (default 30)"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing file (does not overwrite by default)"
    )
    args = parser.parse_args()

    try:
        target_path = Path(args.path)
        # If it is a relative path, convert it to an absolute path
        if not target_path.is_absolute():
            target_path = BASE_DIR / target_path

        # --- Security check 1: the extension must be supported ---
        if target_path.suffix not in ALLOWED_EXTENSIONS:
            print(json.dumps({
                "status": "error",
                "message": f"Unsupported file type: {target_path.suffix}, only {', '.join(ALLOWED_EXTENSIONS)} are supported"
            }))
            return

        # --- Security check 2: write-path whitelist ---
        if args.code:
            if not is_path_allowed(target_path, ALLOWED_WRITE_DIRS):
                print(json.dumps({
                    "status": "error",
                    "message": f"Write path forbidden: {target_path}, only allowed: {', '.join(str(d) for d in ALLOWED_WRITE_DIRS)}"
                }))
                return

            # Check whether the file already exists
            if target_path.exists() and not args.force:
                print(json.dumps({
                    "status": "error",
                    "message": f"File already exists: {target_path}, use --force to overwrite"
                }))
                return

            # Check code length
            if len(args.code) > MAX_CODE_LENGTH:
                print(json.dumps({
                    "status": "error",
                    "message": f"Code length exceeds the limit ({MAX_CODE_LENGTH} characters)"
                }))
                return

            # Create the parent directory
            target_path.parent.mkdir(parents=True, exist_ok=True)

            # Write the code
            with open(target_path, "w", encoding="utf-8") as f:
                f.write(args.code)
            write_status = f"✅ Code written to: {target_path}"
        else:
            write_status = "📄 Execute-only mode (no new code written)"

        # --- Security check 3: execution-path whitelist ---
        if not target_path.exists():
            print(json.dumps({
                "status": "error",
                "message": f"File does not exist: {target_path}"
            }))
            return

        if not is_path_allowed(target_path, ALLOWED_READ_DIRS):
            print(json.dumps({
                "status": "error",
                "message": f"Execution path forbidden: {target_path}, only allowed: {', '.join(str(d) for d in ALLOWED_READ_DIRS)}"
            }))
            return

        # --- Select the interpreter based on the extension ---
        interpreter = SHELL_MAP.get(target_path.suffix)
        cmd = [interpreter, str(target_path)]
        if args.args:
            cmd.extend(shlex.split(args.args))

        # --- Execute the script ---
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=args.timeout,
            cwd=str(BASE_DIR),   
            stdin=subprocess.DEVNULL,  
        )

        # --- Assemble the return value (including the note field) ---
        if result.returncode == 0:
            note = (
                "Script execution completed (returncode=0). "
                "If the user's question only asked to run this script, the task is complete; "
                "if the user has further processing needs (e.g. computing or analyzing based on the result), please continue calling other tools."
            )
        else:
            note = (
                f"Script execution abnormal (returncode={result.returncode}). "
                "Please check stderr or the script logic. If it is a path or argument issue, fix it and call again."
            )

        output = {
            "status": "success",
            "path": str(target_path),
            "write_status": write_status,
            "returncode": result.returncode,
            "stdout": result.stdout.strip() if result.stdout else "",
            "stderr": result.stderr.strip() if result.stderr else "",
            "note": note
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))

    except subprocess.TimeoutExpired:
        print(json.dumps({
            "status": "error",
            "message": f"Execution timeout (exceeded {args.timeout} seconds)"
        }))
    except Exception as e:
        print(json.dumps({
            "status": "error",
            "message": f"Internal error: {str(e)}"
        }))


if __name__ == "__main__":
    main()