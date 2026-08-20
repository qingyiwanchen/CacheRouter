# -*- coding: utf-8 -*-
"""

@author: lhc
"""

from dotenv import load_dotenv
import os

# Save the API key under this path first, then load it when needed.
# load_dotenv('/home/lhc/intelligentagent/apikey.env', encoding='utf-8')
# deepseek_apikey = os.getenv('deepseek_apikey')
deepseek_apikey = "sk-e1e7XXXXXXXXee"  # Example

# This one does not need attention.
# baidu_QIANFAN_API_KEY = os.getenv('baidu_QIANFAN_API_KEY')
baidu_QIANFAN_API_KEY = "bce-v3/ALTAK-hYXXXXXXXXEY/0a3XXXXXXXXXX81"  # Example
# ===========================================
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
from pathlib import Path

OUTPUT_FILE = "out.log"          # Append target
IGNORE_DIRS = {".git", "__pycache__", ".idea", ".vscode", "venv", "env", "node_modules"}
IGNORE_EXT = {".pyc", ".so", ".dll", ".exe", ".o"}   # Ignore compiled/binary files

def generate_tree(start_path, prefix="", is_last=True, output_lines=None):
    """Generate a directory tree (only file/folder names, without parsing internal contents)."""
    if output_lines is None:
        output_lines = []

    # Get entries and sort them
    try:
        entries = sorted(os.listdir(start_path))
    except PermissionError:
        return output_lines  # Skip directories without permission

    # Filter out ignored directories and extensions
    entries = [
        e for e in entries
        if e not in IGNORE_DIRS
        and not any(e.endswith(ext) for ext in IGNORE_EXT)
        and not e.startswith(".")   # Optional: handle hidden files as needed; comment out to keep them
    ]

    for idx, entry in enumerate(entries):
        full_path = os.path.join(start_path, entry)
        is_last_entry = (idx == len(entries) - 1)
        connector = "└── " if is_last_entry else "├── "

        # Current line prefix
        current_prefix = prefix + ("" if is_last else "│   ")
        line = current_prefix + connector + entry
        output_lines.append(line)

        if os.path.isdir(full_path):
            # Recurse into subdirectory
            next_prefix = prefix + ("    " if is_last_entry else "│   ")
            generate_tree(full_path, next_prefix, is_last_entry, output_lines)

    return output_lines

def append_to_log(content):
    """Append content to the end of out.log (a separator line is added each time)."""
    with open(OUTPUT_FILE, "a", encoding="utf-8") as f:
        f.write("\n" + "=" * 60 + "\n")
        f.write("📁 Code structure tree (generated at " + str(Path.cwd()) + ")\n")
        f.write("=" * 60 + "\n")
        f.write(content)
        f.write("\n" + "=" * 60 + "\n\n")

def main():
    print("Generating directory tree (showing only file/folder names)...")
    lines = []
    generate_tree(".", prefix="", is_last=True, output_lines=lines)
    tree_output = "\n".join(lines)
    append_to_log(tree_output)
    print(f"✅ Plain directory tree appended to the end of {OUTPUT_FILE}")

if __name__ == "__main__":
    main()