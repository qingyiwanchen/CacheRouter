#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Skill factory - turns any Python function into a permanent Skill (compatible with the gateway's main entry)
Fix: the entry function is named main to ensure the gateway can recognize it
"""

import argparse
import ast
import json
import sys
from pathlib import Path


def find_project_root() -> Path:
    current = Path(__file__).resolve().parent
    for parent in [current] + list(current.parents):
        if (parent / "gateway_server.py").exists():
            return parent
    return current.parent.parent


BASE_DIR = find_project_root()
SKILLS_DIR = BASE_DIR / "skills"


def parse_function_def(code: str):
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return None, f"Code syntax error: {e}", None

    func_node = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            func_node = node
            break

    if func_node is None:
        return None, "No function definition found", None

    func_name = func_node.name
    params = {}
    defaults = func_node.args.defaults
    pos_args = func_node.args.args
    default_start = len(pos_args) - len(defaults)

    for i, arg in enumerate(pos_args):
        arg_name = arg.arg
        if arg_name in ('self', 'cls'):
            continue

        default_val = None
        if i >= default_start:
            d = defaults[i - default_start]
            if isinstance(d, ast.Constant):
                default_val = d.value

        param_type = "str"
        if default_val is not None:
            if isinstance(default_val, int):
                param_type = "int"
            elif isinstance(default_val, float):
                param_type = "float"
            elif isinstance(default_val, bool):
                param_type = "bool"

        params[arg_name] = {
            "default": default_val,
            "type": param_type,
            "required": default_val is None
        }

    func_source = ast.unparse(func_node)

    imports = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imports.append(ast.unparse(node))

    full_source = "\n".join(imports) + "\n\n" + func_source if imports else func_source
    return func_name, params, full_source


def generate_script_code(skill_name: str, func_name: str, params: dict, user_code: str) -> str:
    """Generate an executable Python script whose entry function is named main"""
    parser_lines = []
    for pname, info in params.items():
        default = info.get("default")
        required = info.get("required", True)
        if required:
            parser_lines.append(
                f'    parser.add_argument("--{pname}", type=str, required=True, help="Parameter: {pname}")'
            )
        else:
            default_str = f'"{default}"' if isinstance(default, str) else str(default)
            parser_lines.append(
                f'    parser.add_argument("--{pname}", type=str, default={default_str}, help="Parameter: {pname}")'
            )

    param_dict_lines = [f'        "{pname}": args.{pname}' for pname in params.keys()]
    param_dict_str = ",\n".join(param_dict_lines)

    needed_imports = []
    if "import json" not in user_code and "from json" not in user_code:
        needed_imports.append("import json")
    if "import sys" not in user_code and "from sys" not in user_code:
        needed_imports.append("import sys")
    if "import traceback" not in user_code and "from traceback" not in user_code:
        needed_imports.append("import traceback")
    if "import argparse" not in user_code and "from argparse" not in user_code:
        needed_imports.append("import argparse")

    imports_block = "\n".join(needed_imports)

    # The entry function is fixed as main, which calls the user function func_name
    script_parts = [
        '#!/usr/bin/env python3',
        '# -*- coding: utf-8 -*-',
        f'"""Auto-generated Skill: {skill_name} Function: wraps the {func_name} function"""',
        '',
    ]

    if imports_block:
        script_parts.append(imports_block)
        script_parts.append('')

    script_parts.append(user_code)
    script_parts.append('')

    script_parts.extend([
        'def main():',
        '    parser = argparse.ArgumentParser(description="' + skill_name + ' function call")',
    ])

    for line in parser_lines:
        script_parts.append(line)

    script_parts.extend([
        '    args = parser.parse_args()',
        '',
        '    params = {',
        param_dict_str,
        '    }',
        '',
        '    try:',
        '        result = ' + func_name + '(**params)',
        '        print(json.dumps({"status": "success", "result": result}, ensure_ascii=False, indent=2))',
        '    except Exception as e:',
        '        error_msg = traceback.format_exc().split("\\n")[-2] or str(e)',
        '        print(json.dumps({"status": "error", "message": error_msg}, ensure_ascii=False))',
        '',
        'if __name__ == "__main__":',
        '    main()',
    ])

    return "\n".join(script_parts)


def generate_skill_md(skill_name: str, description: str, params: dict) -> str:
    param_table_lines = ["| Parameter | Type | Required | Description |", "|-----------|------|----------|-------------|"]
    for pname, info in params.items():
        required = "Yes" if info.get("required", True) else "No"
        ptype = info.get("type", "str")
        param_table_lines.append(f"| --{pname} | {ptype} | {required} | Parameter {pname} |")

    example_parts = []
    for pname, info in params.items():
        if info.get("required", True):
            example_parts.append(f'--{pname} "value"')
        else:
            default = info.get("default")
            if isinstance(default, str):
                example_parts.append(f'--{pname} "{default}"')
            else:
                example_parts.append(f'--{pname} {default}')

    example_cmd = " ".join(example_parts) if example_parts else "(no parameters)"

    md_parts = [
        '---',
        f'name: {skill_name}',
        f'description: {description}',
        '---',
        '',
        f'# {skill_name}',
        '',
        '## Description',
        f'{description}',
        '',
        '## Input Parameters',
    ]
    md_parts.extend(param_table_lines)
    md_parts.extend([
        '',
        '## Usage Example',
        f'python scripts/{skill_name}.py {example_cmd}',
        '',
        '## Output Format',
        'Success: {"status": "success", "result": <return value>}',
        'Failure: {"status": "error", "message": "<error message>"}',
    ])

    return "\n".join(md_parts)


def ensure_package(package_name: str) -> tuple:
    if not package_name:
        raise ValueError("Package name cannot be empty")

    safe_package = package_name.replace('\\', '/').split('/')[0]

    if safe_package != package_name:
        print(f"[INFO] Auto-corrected package name: {package_name} -> {safe_package}", file=sys.stderr)

    package_dir = SKILLS_DIR / safe_package
    created = False

    if not package_dir.exists():
        package_dir.mkdir(parents=True)
        created = True

        default_pkg = {
            "skills-package-name": safe_package,
            "description": f"Skill package: {safe_package} (auto-created by skill-builder)"
        }
        pkg_json_path = package_dir / "package.json"
        pkg_json_path.write_text(
            json.dumps(default_pkg, ensure_ascii=False, indent=2),
            encoding='utf-8'
        )
        print(f"[INFO] Auto-created skill package: {package_dir}", file=sys.stderr)

    return package_dir, created


def validate_generated_code(code: str) -> tuple:
    try:
        ast.parse(code)
        return True, ""
    except SyntaxError as e:
        line = e.lineno or "?"
        col = e.offset or "?"
        return False, f"Syntax error: {e.msg} (line {line}, column {col})"
    except Exception as e:
        return False, f"Validation exception: {str(e)}"


def main():
    parser = argparse.ArgumentParser(
        description="Skill factory - turns any Python function into a permanent Skill"
    )
    parser.add_argument("--function-name", required=True, help="New Skill name (also the folder name)")
    parser.add_argument("--description", required=True, help="Function description")
    parser.add_argument("--code", required=True, help="Python code containing a function definition")
    parser.add_argument(
        "--package",
        required=True,
        help="Target skill package name (e.g. base/calculator; auto-created if it does not exist)"
    )
    args = parser.parse_args()

    skill_name = args.function_name.strip()
    if not skill_name:
        print(json.dumps({"status": "error", "message": "Function name cannot be empty"}))
        sys.exit(1)

    result = parse_function_def(args.code)
    if result[0] is None:
        print(json.dumps({"status": "error", "message": result[1]}))
        sys.exit(1)

    func_name, params, func_source = result

    script_code = generate_script_code(skill_name, func_name, params, func_source)

    is_valid, err_msg = validate_generated_code(script_code)
    if not is_valid:
        print(json.dumps({
            "status": "error",
            "message": f"The generated script has syntax errors, writing blocked: {err_msg}"
        }, ensure_ascii=False, indent=2))
        sys.exit(1)

    try:
        package_dir, package_created = ensure_package(args.package)
    except ValueError as e:
        print(json.dumps({"status": "error", "message": str(e)}))
        sys.exit(1)

    skill_dir = package_dir / skill_name
    scripts_dir = skill_dir / "scripts"

    if skill_dir.exists():
        print(f"[WARN] Skill '{skill_name}' already exists in package '{package_dir.name}', will be overwritten", file=sys.stderr)

    skill_dir.mkdir(parents=True, exist_ok=True)
    scripts_dir.mkdir(exist_ok=True)

    script_path = scripts_dir / f"{skill_name}.py"
    script_path.write_text(script_code, encoding='utf-8')

    md_path = skill_dir / "SKILL.md"
    md_path.write_text(
        generate_skill_md(skill_name, args.description, params),
        encoding='utf-8'
    )

    print(json.dumps({
        "status": "success",
        "message": f"✅ Skill '{skill_name}' created in package '{package_dir.name}'",
        "skill_path": str(skill_dir),
        "package_path": str(package_dir),
        "package_created": package_created,
        "warning": "Please restart the gateway (gateway_server.py) to load the new Skill"
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()