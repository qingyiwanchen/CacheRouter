#!/usr/bin/env python3
"""
MCP unified service gateway (multi-skill-package repository version) - multi-script support + selective loading + automatic hot reload (polling version)
- Scans all first-level subdirectories under --skills-root as independent skill packages
- Adds the --packages argument to specify only certain packages to load; passing an empty string \"\" means loading no packages
- Hot reload is enabled by default (polling interval is controlled by RELOAD_INTERVAL, default 5 seconds)
- No need to install watchdog; implemented with the pure standard library
- Supports environment variables to control whether the long description in SKILL.md is exported
- Fixes parse_skill_md to fully read multi-line descriptions (preserving blank lines)
- Fixes export_package_index atomic writing to prevent corruption from concurrent reads
- All logs are written to stderr to avoid polluting MCP's stdout communication
- Redirects stdout/stderr when importing skill modules to prevent top-level print statements from polluting the protocol
"""

import asyncio
import json
import sys
import inspect
import importlib.util
import argparse
import ast
import io
import re
import contextlib
import time
import threading
import os
import tempfile
from pathlib import Path

from mcp.server import Server, NotificationOptions
from mcp.server.models import InitializationOptions
import mcp.types as types

# ==========================================
# 0. Global configuration
# ==========================================
DESC_TOKEN_LIMIT = 560
FULL_DOC_LIMIT = 20000
MAX_FUNCTION_DOC_LENGTH = 800
RELOAD_INTERVAL = 5               # Hot reload polling interval (seconds); set to 0 or None to disable hot reload

# ---------- Whether to write the long description of SKILL.md into the index (supports environment variable override) ----------
NEED_SKILL_MD_DESCRIPTION = os.environ.get("NEED_SKILL_MD_DESCRIPTION", "true").lower() == "true"
SKILL_MD_DESC_MAX_LEN = 5000       # Truncation length for the long description (characters); set to 0 to disable truncation

# ==========================================
# 1. Path configuration
# ==========================================
BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

# ==========================================
# 2. Tool registration container (global)
# ==========================================
tool_registry = {}

# ==========================================
# 3. Safe print (output to stderr, does not pollute stdout)
# ==========================================
def SafePrint(text: str) -> None:
    try:
        print(text, file=sys.stderr)
    except UnicodeEncodeError:
        print(text.encode('utf-8', errors='replace').decode('utf-8'), file=sys.stderr)


# ==========================================
# 4. Parse SKILL.md (correctly parse multi-line description, preserving blank lines)
# ==========================================
def parse_skill_md(skill_dir: Path) -> tuple:
    """
    Parse SKILL.md and return (name, description, content).
    Supports multi-line description text (starting with | or >), preserving blank lines.
    """
    skill_md_path = skill_dir / "SKILL.md"
    if not skill_md_path.exists():
        return None, None, None
    try:
        content = skill_md_path.read_text(encoding='utf-8')
        match = re.search(r'^---\s*\n(.*?)\n---\s*\n', content, re.DOTALL | re.MULTILINE)
        if not match:
            return skill_dir.name, None, content
        yaml_text = match.group(1)
        lines = yaml_text.splitlines()
        name = None
        description = None
        i = 0
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()
            if not stripped:
                i += 1
                continue
            if stripped.startswith('name:'):
                name = stripped[len('name:'):].strip()
            elif stripped.startswith('description:'):
                rest = stripped[len('description:'):].strip()
                if rest.startswith('|') or rest.startswith('>'):
                    i += 1
                    desc_lines = []
                    while i < len(lines):
                        current = lines[i]
                        if current == '':
                            desc_lines.append('')
                            i += 1
                            continue
                        if current.startswith((' ', '\t')):
                            desc_lines.append(current.lstrip())
                            i += 1
                        else:
                            break
                    description = '\n'.join(desc_lines)
                    if description == '':
                        description = None
                    continue
                else:
                    description = rest
            i += 1
        return name, description, content
    except Exception as e:
        SafePrint(f"[WARN] Failed to parse SKILL.md {skill_md_path}: {e}")
        return None, None, None


# ==========================================
# 5. AST parser
# ==========================================
def parse_argparse_from_source(main_func):
    try:
        source = inspect.getsource(main_func)
    except Exception:
        return None
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None

    parser_name = None
    description = ""
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            if (isinstance(node.targets[0], ast.Name) and
                isinstance(node.value, ast.Call) and
                isinstance(node.value.func, ast.Attribute) and
                node.value.func.attr == "ArgumentParser"):
                parser_name = node.targets[0].id
                for kw in node.value.keywords:
                    if kw.arg == "description" and isinstance(kw.value, ast.Constant):
                        description = kw.value.value
                break

    if not parser_name:
        return None

    args_defs = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            call = node.value
            if (isinstance(call.func, ast.Attribute) and
                call.func.attr == "add_argument" and
                isinstance(call.func.value, ast.Name) and
                call.func.value.id == parser_name):
                args_defs.append(call)

    properties = {}
    required = []

    for call in args_defs:
        option_strings = []
        positional_args = []
        for arg in call.args:
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                if arg.value.startswith("-"):
                    option_strings.append(arg.value)
                else:
                    positional_args.append(arg.value)

        name = None
        long_opts = [opt for opt in option_strings if opt.startswith("--")]
        if long_opts:
            name = long_opts[0].lstrip("-")
        elif option_strings:
            name = option_strings[0].lstrip("-")
        elif positional_args:
            name = positional_args[0]

        if not name:
            for kw in call.keywords:
                if kw.arg == "dest" and isinstance(kw.value, ast.Constant):
                    name = kw.value.value
                    break
            if not name:
                continue

        param_type = "string"
        param_help = ""
        param_choices = None
        param_default = None
        is_required = False
        is_flag = False

        for kw in call.keywords:
            if kw.arg == "help" and isinstance(kw.value, ast.Constant):
                param_help = kw.value.value
            elif kw.arg == "type":
                if isinstance(kw.value, ast.Name):
                    if kw.value.id == "int":
                        param_type = "integer"
                    elif kw.value.id == "float":
                        param_type = "number"
                    elif kw.value.id == "bool":
                        param_type = "boolean"
            elif kw.arg == "choices":
                if isinstance(kw.value, ast.List):
                    param_choices = [elt.value for elt in kw.value.elts if isinstance(elt, ast.Constant)]
            elif kw.arg == "default" and isinstance(kw.value, ast.Constant):
                param_default = kw.value.value
            elif kw.arg == "required" and isinstance(kw.value, ast.Constant):
                is_required = kw.value.value
            elif kw.arg == "action":
                if isinstance(kw.value, ast.Constant) and kw.value.value in ("store_true", "store_false"):
                    param_type = "boolean"
                    is_flag = True
                    param_default = False if kw.value.value == "store_true" else True
            elif kw.arg == "nargs":
                if isinstance(kw.value, ast.Constant) and kw.value.value == "?":
                    is_required = False

        if is_required:
            required.append(name)
        elif not option_strings and param_default is None and not is_flag:
            if name not in required:
                required.append(name)

        prop = {"type": param_type}
        if param_help:
            prop["description"] = param_help
        if param_choices:
            prop["enum"] = param_choices
        if param_default is not None:
            prop["default"] = param_default
        if is_flag:
            prop["is_flag"] = True

        properties[name] = prop

    schema = {
        "type": "object",
        "properties": properties,
        "required": required
    }
    return {"description": description, "schema": schema}


def extract_schema_from_parser(parser: argparse.ArgumentParser) -> dict:
    properties = {}
    required = []
    for action in parser._actions:
        if action.dest in ["help", "version"]:
            continue
        if action.option_strings:
            long_opts = [opt for opt in action.option_strings if opt.startswith("--")]
            name = long_opts[0].lstrip("-") if long_opts else action.option_strings[0].lstrip("-")
        else:
            name = action.dest

        if action.type is int:
            param_type = "integer"
        elif action.type is float:
            param_type = "number"
        elif isinstance(action, argparse._StoreTrueAction) or isinstance(action, argparse._StoreFalseAction):
            param_type = "boolean"
            is_flag = True
        else:
            param_type = "string"
            is_flag = False

        param_enum = list(action.choices) if action.choices else None
        param_desc = action.help or ""
        param_default = action.default if action.default != argparse.SUPPRESS else None

        is_required = action.required
        if not action.option_strings and action.default is None and action.nargs not in ("?", "*", "+"):
            is_required = True

        prop = {"type": param_type}
        if param_desc:
            prop["description"] = param_desc
        if param_enum:
            prop["enum"] = param_enum
        if param_default is not None:
            prop["default"] = param_default
        if is_flag:
            prop["is_flag"] = True

        if is_required:
            required.append(name)

        properties[name] = prop

    return {
        "type": "object",
        "properties": properties,
        "required": required
    }


def truncate_desc(text: str, token_limit: int = DESC_TOKEN_LIMIT) -> str:
    if not text:
        return ""
    max_chars = int(token_limit * 1.5)
    if len(text) <= max_chars:
        return text
    truncate_point = text[:max_chars].rfind("。")
    if truncate_point == -1:
        truncate_point = text[:max_chars].rfind(".")
    if truncate_point == -1:
        truncate_point = max_chars
    return text[:truncate_point+1] + "..."


def load_package_metadata(package_dir: Path):
    pkg_json = package_dir / "package.json"
    if pkg_json.exists():
        try:
            data = json.loads(pkg_json.read_text(encoding='utf-8'))
            name = data.get("skills-package-name")
            if name is None:
                name = data.get("name")
            if name is None:
                name = package_dir.name
            description = data.get("description", f"Skill package: {package_dir.name}")
            return name, description
        except Exception as e:
            SafePrint(f"[WARN] Failed to parse {pkg_json}: {e}")
    return package_dir.name, f"Skill package: {package_dir.name}"


def discover_and_load_skills(package_dir: Path, package_name: str, registry: dict = None):
    if registry is None:
        registry = {}
    if not package_dir.exists():
        SafePrint(f"[INFO] Skill package directory does not exist: {package_dir}")
        return []

    tools_meta = []

    for skill_dir in package_dir.iterdir():
        if not skill_dir.is_dir():
            continue

        scripts_dir = skill_dir / "scripts"
        if not scripts_dir.exists():
            continue

        skill_md_name, skill_md_desc, skill_md_content = parse_skill_md(skill_dir)

        if skill_md_desc and SKILL_MD_DESC_MAX_LEN > 0 and len(skill_md_desc) > SKILL_MD_DESC_MAX_LEN:
            skill_md_desc = skill_md_desc[:SKILL_MD_DESC_MAX_LEN] + "..."

        for py_file in scripts_dir.glob("*.py"):
            if py_file.name.startswith("_"):
                continue

            try:
                spec = importlib.util.spec_from_file_location(py_file.stem, py_file)
                if not spec or not spec.loader:
                    continue
                module = importlib.util.module_from_spec(spec)

                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    spec.loader.exec_module(module)

                if not hasattr(module, 'main'):
                    SafePrint(f"[SKIP] {py_file} has no main function, not registered as an independent tool")
                    continue

                main_func = module.main
                module_doc = inspect.getdoc(module) or ""

                parsed = parse_argparse_from_source(main_func)
                if not parsed:
                    parser = None
                    for name, obj in module.__dict__.items():
                        if isinstance(obj, argparse.ArgumentParser):
                            parser = obj
                            break
                    if parser:
                        desc = parser.description or module_doc or f"Execute the functionality provided by {py_file.stem}"
                        input_schema = extract_schema_from_parser(parser)
                        parsed = {"description": desc, "schema": input_schema}
                    else:
                        SafePrint(f"[SKIP] {py_file} argument structure cannot be parsed")
                        continue

                tool_desc = parsed["description"] or module_doc or f"Execute the functionality provided by {py_file.stem}"
                tool_desc = truncate_desc(tool_desc, DESC_TOKEN_LIMIT)
                input_schema = parsed["schema"]

                functions_doc = {}
                for func_name, func_obj in inspect.getmembers(module, inspect.isfunction):
                    doc = inspect.getdoc(func_obj)
                    if doc:
                        functions_doc[func_name] = doc[:MAX_FUNCTION_DOC_LENGTH]

                unique_name = f"{package_name}__{skill_dir.name}__{py_file.stem}"
                tool_desc_with_pkg = f"[{package_name}/{skill_dir.name}] {tool_desc}"

                def make_adapter(mod_func, schema):
                    def adapter_handler(**kwargs):
                        try:
                            fake_args = [sys.argv[0]]
                            for k, v in kwargs.items():
                                prop = schema.get("properties", {}).get(k, {})
                                ptype = prop.get("type", "string")
                                is_flag = prop.get("is_flag", False)

                                if ptype == "boolean":
                                    if is_flag:
                                        if v is True:
                                            fake_args.append(f"--{k}")
                                    else:
                                        fake_args.append(f"--{k}")
                                        fake_args.append("1" if v is True else "0")
                                else:
                                    fake_args.append(f"--{k}")
                                    fake_args.append(str(v))

                            old_argv = sys.argv
                            sys.argv = fake_args

                            output_buffer = io.StringIO()
                            with contextlib.redirect_stdout(output_buffer), \
                                 contextlib.redirect_stderr(output_buffer):
                                try:
                                    mod_func()
                                    output = output_buffer.getvalue()
                                    try:
                                        json.loads(output)
                                    except json.JSONDecodeError:
                                        pass
                                    return output
                                except SystemExit:
                                    return json.dumps({"status": "error", "message": "Argument parsing failed, please check the argument format"})
                                finally:
                                    sys.argv = old_argv
                        except Exception as e:
                            return json.dumps({"status": "error", "message": f"Internal exception during tool execution: {str(e)}"})
                    return adapter_handler

                if unique_name in registry:
                    SafePrint(f"[WARN] Tool name '{unique_name}' already exists, skipping registration")
                    continue

                registry[unique_name] = {
                    "handler": make_adapter(main_func, input_schema),
                    "description": tool_desc_with_pkg,
                    "full_doc": f"{module_doc}\n\n{skill_md_desc or ''}"[:FULL_DOC_LIMIT],
                    "inputSchema": input_schema,
                    "package": package_name,
                    "skill_dir": skill_dir.name,
                    "script_file": py_file.name,
                }
                SafePrint(f"[OK] Successfully loaded: {unique_name}")

                params_desc = {}
                for pname, prop in input_schema.get("properties", {}).items():
                    p_desc = prop.get("description", "")
                    p_type = prop.get("type", "string")
                    if prop.get("is_flag"):
                        p_desc = f"[Flag] {p_desc}"
                    if not p_desc:
                        p_desc = f"Type: {p_type}"
                    if "default" in prop:
                        p_desc += f" (default: {prop['default']})"
                    if "enum" in prop:
                        p_desc += f" (allowed values: {', '.join(prop['enum'])})"
                    params_desc[pname] = p_desc

                tool_entry = {
                    "name": unique_name,
                    "description": tool_desc_with_pkg,
                    "skill_md_description": skill_md_desc or "",
                    "module_docstring": module_doc[:500] if module_doc else "",
                    "params": params_desc,
                }
                if functions_doc:
                    tool_entry["functions"] = functions_doc
                # === 新增：将完整的 SKILL.md 内容存入 tool_entry ===
                if skill_md_content is not None:
                    tool_entry["skill_md_content"] = skill_md_content

                tools_meta.append(tool_entry)

            except Exception as e:
                SafePrint(f"[ERR] Failed to load {py_file.name}: {e}")

    return tools_meta


def export_package_index(package_name: str, package_description: str, tools_meta: list):
    try:
        index_dir = BASE_DIR / "tool_index"
        index_dir.mkdir(parents=True, exist_ok=True)
        index_path = index_dir / f"{package_name}.json"

        index_data = {
            "package": {
                "name": package_name,
                "description": package_description
            },
            "tools": {}
        }

        for tool in tools_meta:
            tool_entry = {
                "description": tool["description"],
                "params": tool["params"]
            }
            if NEED_SKILL_MD_DESCRIPTION:
                tool_entry["skill_md_description"] = tool.get("skill_md_description", "")
            if tool.get("module_docstring"):
                tool_entry["module_docstring"] = tool["module_docstring"]
            if tool.get("functions"):
                tool_entry["functions"] = tool["functions"]
            # === 新增：将完整的 SKILL.md 内容写入索引 ===
            if tool.get("skill_md_content") is not None:
                tool_entry["skill_md_content"] = tool["skill_md_content"]

            index_data["tools"][tool["name"]] = tool_entry

        with tempfile.NamedTemporaryFile(
            mode='w',
            encoding='utf-8',
            dir=str(index_dir),
            prefix='.tmp_',
            suffix='.json',
            delete=False
        ) as tmp_file:
            json.dump(index_data, tmp_file, ensure_ascii=False, indent=2)
            tmp_path = Path(tmp_file.name)

        os.replace(str(tmp_path), str(index_path))

        SafePrint(f"[INFO] Tool index exported to {index_path}, containing {len(tools_meta)} tools")
    except Exception as e:
        SafePrint(f"[WARN] Failed to export index: {e}")
        if 'tmp_path' in locals() and tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass


def cleanup_orphan_indexes(active_packages: list):
    index_dir = BASE_DIR / "tool_index"
    if not index_dir.exists():
        return

    active_set = set(active_packages)
    for json_file in index_dir.glob("*.json"):
        pkg_name = json_file.stem
        if pkg_name not in active_set:
            try:
                json_file.unlink()
                SafePrint(f"[INFO] Deleted orphan index file: {json_file.name} (corresponding package removed)")
            except Exception as e:
                SafePrint(f"[WARN] Failed to delete orphan index file {json_file.name}: {e}")


def load_all_packages(skills_root: Path, target_packages: set = None) -> dict:
    new_registry = {}
    loaded_packages = []

    for package_dir in skills_root.iterdir():
        if not package_dir.is_dir():
            continue
        if package_dir.name.startswith("."):
            continue

        pkg_name, pkg_desc = load_package_metadata(package_dir)

        if target_packages is not None and pkg_name not in target_packages:
            SafePrint(f"[INFO] Skipping skill package: {pkg_name} (not in the --packages list)")
            continue

        SafePrint(f"\n[INFO] Discovered skill package: {pkg_name}")
        SafePrint(f"      Description: {pkg_desc}")
        SafePrint(f"      Path: {package_dir}")

        tools_meta = discover_and_load_skills(package_dir, pkg_name, registry=new_registry)
        export_package_index(pkg_name, pkg_desc, tools_meta)
        loaded_packages.append(pkg_name)

    cleanup_orphan_indexes(loaded_packages)
    return new_registry


class PollingReloader:
    def __init__(self, skills_root: Path, target_packages: set, interval: int = RELOAD_INTERVAL):
        self.skills_root = skills_root
        self.target_packages = target_packages
        self.interval = interval
        self._snapshot = {}
        self._running = False
        self._thread = None
        self._lock = threading.Lock()

    def _take_snapshot(self) -> dict:
        snapshot = {}
        extensions = {'.py', '.md', '.txt', '.json', '.yaml', '.yml'}
        for ext in extensions:
            for file_path in self.skills_root.rglob(f'*{ext}'):
                if '__pycache__' in file_path.parts:
                    continue
                rel_path = str(file_path.relative_to(self.skills_root))
                try:
                    stat = file_path.stat()
                    snapshot[rel_path] = (stat.st_mtime, stat.st_size)
                except OSError:
                    continue
        return snapshot

    def _reload(self):
        with self._lock:
            SafePrint("\n[RELOAD] Detected skill file changes, reloading...")
            try:
                new_registry = load_all_packages(self.skills_root, self.target_packages)
                global tool_registry
                tool_registry = new_registry
                SafePrint(f"[RELOAD] ✅ Hot reload successful! Currently {len(tool_registry)} tools in total.")
            except Exception as e:
                SafePrint(f"[RELOAD] ❌ Reload failed: {e}")

    def _poll_loop(self):
        self._snapshot = self._take_snapshot()
        while self._running:
            time.sleep(self.interval)
            new_snapshot = self._take_snapshot()
            if new_snapshot != self._snapshot:
                self._snapshot = new_snapshot
                self._reload()

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()
        SafePrint(f"[INFO] Hot reload polling started (interval {self.interval} seconds, directory: {self.skills_root})")

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=1)


app = Server("unified-gateway-server")

@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name=unique_name,
            description=meta["description"],
            inputSchema=meta["inputSchema"]
        )
        for unique_name, meta in tool_registry.items()
    ]

@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    meta = tool_registry.get(name)
    if not meta:
        raise ValueError(f"Unknown tool: {name}")
    try:
        handler = meta["handler"]
        result_text = handler(**arguments)
        # full_doc = meta.get("full_doc", "")
        combined = result_text
        return [types.TextContent(type="text", text=combined)]
    except Exception as e:
        return [types.TextContent(type="text", text=json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False))]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="MCP unified service gateway (multi-skill-package repository, multi-script support)")
    parser.add_argument(
        "--skills-root",
        type=str,
        default="skills",
        help="Root directory of the skill repository; all its subdirectories are scanned as skill packages, default: skills"
    )
    parser.add_argument(
        "--packages",
        type=str,
        default=None,
        help="Specify the skill package names to load (comma-separated), e.g.: base,calculator. If not specified, all packages are loaded; passing an empty string \"\" means loading no packages"
    )
    args, unknown = parser.parse_known_args()

    skills_root = BASE_DIR / args.skills_root

    if not skills_root.exists():
        SafePrint(f"[ERROR] Skill repository root directory does not exist: {skills_root}")
        sys.exit(1)

    SafePrint(f"[INFO] Scanning skill repository: {skills_root}")

    # ---------- Parse the --packages argument, supporting empty string ----------
    if args.packages is None:
        target_packages = None
        SafePrint("[INFO] Loading all skill packages (--packages not specified)")
    else:
        # If the argument is an empty string, it means loading no packages
        if args.packages.strip() == "":
            target_packages = set()
            SafePrint("[INFO] Loading no skill packages (--packages is an empty string)")
        else:
            target_packages = set([p.strip() for p in args.packages.split(",") if p.strip()])
            if target_packages:
                SafePrint(f"[INFO] Only loading specified packages: {', '.join(target_packages)}")
            else:
                # If everything is empty after splitting (e.g. \"base,,geography\"), treat as an empty set
                target_packages = set()
                SafePrint("[INFO] Loading no skill packages (no valid package names)")

    # ---- Initial load ----
    tool_registry = load_all_packages(skills_root, target_packages)

    SafePrint(f"\n[INFO] Loaded {len(tool_registry)} tools in total (including package prefixes)")

    # ---- Hot reload (enabled by default) ----
    if RELOAD_INTERVAL and RELOAD_INTERVAL > 0:
        reloader = PollingReloader(skills_root, target_packages, interval=RELOAD_INTERVAL)
        reloader.start()
    else:
        SafePrint("[INFO] Hot reload disabled (RELOAD_INTERVAL is 0 or None)")

    async def main():
        from mcp.server.stdio import stdio_server
        async with stdio_server() as (read_stream, write_stream):
            init_options = InitializationOptions(
                server_name="gateway-repository",
                server_version="1.0.0",
                capabilities=app.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                )
            )
            await app.run(read_stream, write_stream, init_options)

    asyncio.run(main())