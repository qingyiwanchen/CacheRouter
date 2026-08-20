#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
File operator - wraps common file operations (read, write, append, count, search, list, copy, move, delete)
When called, the --action argument must be specified; available operations: list, read, write, append, count, search, copy, move, delete
If no argument is specified, it defaults to executing list on the current directory.

Usage examples:
  file-operator --action list --path ./temp
  file-operator --action delete --path ./temp/unused.txt --force

Security restriction: limited to whitelisted paths (./skills/other/、./temp/, ./generated/, ./coding_test/, /tmp/)
"""

import argparse
import json
import shutil
import sys
from pathlib import Path


def find_project_root() -> Path:
    """Search upward from the current file's location to find the project root directory"""
    current = Path(__file__).resolve().parent
    for parent in [current] + list(current.parents):
        if (parent / "gateway_server.py").exists():
            return parent
    return current.parent.parent.parent.parent


BASE_DIR = find_project_root()

# Security whitelist
ALLOWED_DIRS = [
    BASE_DIR,
    BASE_DIR / "skills" / "other",
    BASE_DIR / "temp",
    BASE_DIR / "generated",
    BASE_DIR / "coding_test",
    Path("/tmp"),
]


def is_path_allowed(target_path: Path, for_write: bool = False) -> bool:
    try:
        target_abs = target_path.resolve()
        for base in ALLOWED_DIRS:
            base_abs = base.resolve()
            # If it is a write operation and the whitelisted directory is the project root, forbid it
            if for_write and base_abs == BASE_DIR.resolve():
                continue
            # Check whether target_abs is under base_abs (including equal)
            try:
                target_abs.relative_to(base_abs)
                return True
            except ValueError:
                continue
        return False
    except Exception:
        return False


def safe_path(path_str: str, for_write: bool = False) -> Path:
    p = Path(path_str)
    if not p.is_absolute():
        p = BASE_DIR / p
    if not is_path_allowed(p, for_write):
        raise PermissionError(f"Path is not on the whitelist: {p}")
    return p


def action_list(path: str, max_items: int, show_hidden: bool):
    p = safe_path(path, for_write=False)
    if not p.exists():
        return {"status": "error", "message": f"Directory does not exist: {p}"}
    if not p.is_dir():
        return {"status": "error", "message": f"Path is not a directory: {p}"}
    items = []
    for entry in sorted(p.iterdir()):
        if entry.name.startswith(".") and not show_hidden:
            continue
        stat = entry.stat()
        items.append({
            "name": entry.name,
            "type": "dir" if entry.is_dir() else "file",
            "size": stat.st_size if entry.is_file() else 0,
            "modified": stat.st_mtime
        })
    return {
        "status": "success",
        "path": str(p),
        "items": items[:max_items],
        "total": len(items),
        "truncated": len(items) > max_items
    }


def action_read(path: str, lines: int, full: bool):
    p = safe_path(path, for_write=False)
    if not p.exists():
        return {"status": "error", "message": f"File does not exist: {p}"}
    if p.is_dir():
        return {"status": "error", "message": f"Path is a directory, not a file: {p}"}
    content = p.read_text(encoding="utf-8")
    all_lines = content.splitlines()
    total_lines = len(all_lines)
    display_lines = all_lines if full else all_lines[:lines]
    return {
        "status": "success",
        "path": str(p),
        "total_lines": total_lines,
        "chars": len(content),
        "content": "\n".join(display_lines),
        "truncated": total_lines > len(display_lines)
    }


def action_write(path: str, content: str, force: bool):
    p = safe_path(path, for_write=True)
    if p.exists() and not force:
        return {"status": "error", "message": f"File already exists: {p}, use --force to overwrite"}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return {
        "status": "success",
        "path": str(p),
        "action": "write",
        "bytes": len(content.encode("utf-8"))
    }


def action_append(path: str, content: str, newline: bool):
    p = safe_path(path, for_write=True)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(content + ("\n" if newline else ""))
    return {
        "status": "success",
        "path": str(p),
        "action": "append",
        "bytes": len(content.encode("utf-8"))
    }


def action_count(path: str):
    p = safe_path(path, for_write=False)
    if not p.exists():
        return {"status": "error", "message": f"File does not exist: {p}"}
    content = p.read_text(encoding="utf-8")
    lines = content.splitlines()
    return {
        "status": "success",
        "path": str(p),
        "lines": len(lines),
        "words": len(content.split()),
        "chars": len(content),
        "size_bytes": p.stat().st_size
    }


def action_search(path: str, pattern: str, max_results: int, case_sensitive: bool):
    p = safe_path(path, for_write=False)
    if not p.exists():
        return {"status": "error", "message": f"File does not exist: {p}"}
    content = p.read_text(encoding="utf-8")
    lines = content.splitlines()
    matches = []
    search_pattern = pattern if case_sensitive else pattern.lower()
    for i, line in enumerate(lines, 1):
        search_line = line if case_sensitive else line.lower()
        if search_pattern in search_line:
            matches.append({
                "line_num": i,
                "content": line.strip()[:200] + ("..." if len(line) > 200 else "")
            })
            if len(matches) >= max_results:
                break
    return {
        "status": "success",
        "path": str(p),
        "pattern": pattern,
        "matches": matches,
        "total_matches": len(matches),
        "case_sensitive": case_sensitive
    }


def action_copy(source: str, dest: str, force: bool):
    src = safe_path(source, for_write=False)
    dst = safe_path(dest, for_write=True)
    if not src.exists():
        return {"status": "error", "message": f"Source path does not exist: {src}"}
    if dst.exists():
        if dst.is_dir():
            if not force:
                return {"status": "error", "message": f"Destination is an existing directory: {dst}, use --force"}
            shutil.rmtree(dst)
        else:
            if not force:
                return {"status": "error", "message": f"Destination file already exists: {dst}, use --force"}
            dst.unlink()
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)
    return {"status": "success", "source": str(src), "dest": str(dst), "action": "copy"}


def action_move(source: str, dest: str, force: bool):
    src = safe_path(source, for_write=False)
    dst = safe_path(dest, for_write=True)
    if not src.exists():
        return {"status": "error", "message": f"Source path does not exist: {src}"}
    if dst.exists():
        if dst.is_dir():
            if not force:
                return {"status": "error", "message": f"Destination is an existing directory: {dst}, use --force"}
            shutil.rmtree(dst)
        else:
            if not force:
                return {"status": "error", "message": f"Destination file already exists: {dst}, use --force"}
            dst.unlink()
    shutil.move(str(src), str(dst))
    return {"status": "success", "source": str(src), "dest": str(dst), "action": "move"}


def action_delete(path: str, recursive: bool):
    p = safe_path(path, for_write=True)
    if not p.exists():
        return {"status": "error", "message": f"Path does not exist: {p}"}
    if p == BASE_DIR:
        return {"status": "error", "message": "Deleting the project root directory is forbidden"}
    if p.is_dir():
        if not recursive:
            p.rmdir()
        else:
            shutil.rmtree(p)
    else:
        p.unlink()
    return {"status": "success", "path": str(p), "action": "delete"}


def main():
    # If no arguments are provided, default to list
    if len(sys.argv) == 1:
        result = action_list(".", 50, False)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    # Use the traditional --action argument (subparsers are no longer used)
    parser = argparse.ArgumentParser(description="File operator - common file operations")
    parser.add_argument(
        "--action",
        required=True,
        choices=["list", "read", "write", "append", "count", "search", "copy", "move", "delete"],
        help="Operation type"
    )

    # Common arguments
    parser.add_argument("--path", help="File/directory path")
    parser.add_argument("--source", help="Source path (copy/move)")
    parser.add_argument("--dest", help="Destination path (copy/move)")
    parser.add_argument("--content", help="Content (write/append)")
    parser.add_argument("--pattern", help="Search pattern (search)")
    parser.add_argument("--lines", type=int, default=50, help="Number of lines to display (read, default 50)")
    parser.add_argument("--max-items", type=int, default=50, help="Maximum number of entries (list, default 50)")
    parser.add_argument("--max-results", type=int, default=20, help="Maximum number of results (search, default 20)")
    parser.add_argument("--force", action="store_true", help="Force overwrite/delete")
    parser.add_argument("--recursive", action="store_true", help="Recursively delete a directory")
    parser.add_argument("--full", action="store_true", help="Show full content (read)")
    parser.add_argument("--newline", action="store_true", help="Append a newline after (append)")
    parser.add_argument("--show-hidden", action="store_true", help="Show hidden files (list)")
    parser.add_argument("--case-sensitive", action="store_true", help="Case-sensitive (search)")

    args = parser.parse_args()

    try:
        if args.action == "list":
            result = action_list(args.path or ".", args.max_items, args.show_hidden)
        elif args.action == "read":
            if not args.path:
                raise ValueError("read requires --path")
            result = action_read(args.path, args.lines, args.full)
        elif args.action == "write":
            if not args.path or args.content is None:
                raise ValueError("write requires --path and --content")
            result = action_write(args.path, args.content, args.force)
        elif args.action == "append":
            if not args.path or args.content is None:
                raise ValueError("append requires --path and --content")
            result = action_append(args.path, args.content, args.newline)
        elif args.action == "count":
            if not args.path:
                raise ValueError("count requires --path")
            result = action_count(args.path)
        elif args.action == "search":
            if not args.path or not args.pattern:
                raise ValueError("search requires --path and --pattern")
            result = action_search(args.path, args.pattern, args.max_results, args.case_sensitive)
        elif args.action == "copy":
            if not args.source or not args.dest:
                raise ValueError("copy requires --source and --dest")
            result = action_copy(args.source, args.dest, args.force)
        elif args.action == "move":
            if not args.source or not args.dest:
                raise ValueError("move requires --source and --dest")
            result = action_move(args.source, args.dest, args.force)
        elif args.action == "delete":
            if not args.path:
                raise ValueError("delete requires --path")
            result = action_delete(args.path, args.recursive)
        else:
            result = {"status": "error", "message": f"Unknown operation: {args.action}"}

        print(json.dumps(result, ensure_ascii=False, indent=2))

    except ValueError as e:
        print(json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False))
    except PermissionError as e:
        print(json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"status": "error", "message": f"Operation failed: {str(e)}"}, ensure_ascii=False))


if __name__ == "__main__":
    main()