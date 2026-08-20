---
name: skill-builder
description: |\n  Turn a Python function into a permanent MCP Skill (generates SKILL.md + executable script), automatically deciding which skill package to save it to. Only call this when the user explicitly says "persist", "save as a Skill", or "make it a permanent tool". Do not use it for one-off needs (a quick lookup, writing code to run once). Conditions for autonomous persisting: the function is complete and self-contained, may be reused, no equivalent Skill exists in the system, and the code has been verified to have no syntax errors.
---

# skill-builder

## Function
Converts a Python code snippet containing a function definition into a complete Skill that conforms to the auto-discovery specification of `gateway_server.py`, and **intelligently places it in the appropriate skill package**.

**Core capabilities:**
- Automatically parses function parameters (name, default value, type)
- Generates an executable script with `argparse` (outputs JSON)
- Generates a `SKILL.md` with a parameter table and examples
- Preserves the full context of the function (including import statements)
- **Intelligent path selection**: based on the user's specification or the function's purpose, automatically decides which `skills/` subdirectory (package) to place it in; creates the package if it does not exist.

## Input Parameters
| Parameter | Type | Required | Description |
|----------|------|----------|-------------|
| `--function-name` | String | Yes | New Skill name (also the folder name; recommended to match the function name) |
| `--description` | String | Yes | Function description (brief, used in SKILL.md) |
| `--code` | String | Yes | Complete Python code; **must contain at least one function definition** |
| `--package` | String | Yes | Target skill package name (e.g. `base`, `calculator`; auto-created if it does not exist) |

## Auto-inference Rules
| Scenario | Handling |
|----------|----------|
| Parameters with default values (`def f(x=1)`) | Generates `--x` optional parameter, default value filled in automatically |
| Parameters without default values (`def f(x)`) | Generates `--x` required parameter (`required=True`) |
| Default value is `int`/`float`/`bool` | Automatically sets `argparse` `type` |
| Default value is string or other | Treated as string type |
| Multiple functions in the code | Only extracts the **first function** as the main entry; the rest are kept in the script |
| Code contains `import` statements | Fully preserved to ensure the runtime context is correct |

---

## Model Path Selection Guide (Important!)

Before calling this tool, you **must** parse the correct `--package` and `--function-name` from the user's input.

### Step 1: Normalize the user input
1. Replace all `\` with `/`
2. Split by `/` into segments, **removing empty segments** (e.g. consecutive `//` produce empty segments, discard them)
3. Replace all **spaces** within each segment with `-` (e.g. `query weather` becomes `query-weather`)
4. Collapse consecutive `-` (e.g. `query---weather` becomes `query-weather`)
5. Strip leading and trailing `-`
6. **Crucial step: strip the leading `skills` segment**
   - If the **first element** of the segment list is `skills` or `skill` (case-insensitive), **discard that segment**
   - Reason: `skills/` is the system root directory and should not be part of the package name, otherwise it would cause a `/skills/skills/xxx` nesting error

### Step 2: Determine the parsing strategy based on segment count

| Segment count | Strategy | Package name rule | Skill name rule | Example |
|---------------|----------|-------------------|-----------------|--------|
| **1 segment** | Full trust (user knows the rules) | The segment itself | Extracted from `--function-name` or the code | `weathe` -> package=`weathe`, skill=determined by code |
| **2 segments** | Full trust (user knows the rules) | 1st segment | 2nd segment | `weathe/q_wea` -> package=`weathe`, skill=`q_wea` |
| **3~4 segments** | Light compression | All segments except the last, joined with `-` | Last segment | `a/b/c` -> package=`a-b`, skill=`c`<br>`x/y/z/w` -> package=`x-y-z`, skill=`w` |
| **5+ segments** | Tail truncation | **2nd-to-last segment** (if it is a generic word, look further back) | **Last segment** (if it is a generic word, look further back) | `.../skills/base/calculator/scripts/add` -> package=`calculator`, skill=`add` |

### Step 3: "Generic word foolproof" rule for tail truncation

When the segment count is 5 or more, perform tail truncation. But if the truncated word is **too generic**, you need to **look further back**:

| Generic word list (case-insensitive) | Handling |
|--------------------------------------|----------|
| `scripts`, `src`, `lib`, `utils`, `tools`, `common`, `core`, `base`, `misc`, `docs`, `examples`, `tests`, `bin`, `data`, `config`, `conf` | If the 2nd-to-last segment is one of these, **take 1 more segment further back** as the package name (if it is still a generic word, continue back).<br>If the last segment is one of these, **take 1 more segment further back** as the skill name (if it is still a generic word, continue back). |

### Step 4: Handling when the user specifies both a "path" and a "skill name"

If the user says both "save to XXX" and "name it YYY", then:

| Rule | Handling |
|------|----------|
| `/` in the path | Parse independently using the strategy above -> yields the package name |
| `/` in the skill name | **Replace all `/` with `-`** (ensure no `/` is included), replace spaces with `-`, collapse consecutive `-`, strip leading/trailing `-` |
| The path and skill name are **handled independently** | The segment count of the path and the skill name are each processed according to the rules |

### Step 5: Final cleanup check
- The package name and skill name **must not contain** `/` or `\` or spaces
- If there are consecutive `-` (e.g. `a--b`), collapse them into a single `-`
- If there are leading or trailing `-`, remove them
- Ensure the package name and skill name are non-empty (if empty, raise an error and inform the user)

### Step 6: Final check before calling builder.py (very important!)

When constructing the call command for `builder.py`, **make sure to check the following two points**:

1. **`--package` must be a plain string without `/`**. If the parsing produced something like `base/geocoding`, **you must replace `/` with `-`**, making it `base-geocoding`, before passing it in.
2. **`--function-name` must also be a plain string without `/`**. If the user specified a name containing `/` (e.g. `query/weather`), similarly replace `/` with `-` (e.g. `query-weather`).

**Why?** Because `builder.py` directly uses `--package` to create a directory under `skills/`. If you pass `base/geocoding`, it will try to create `skills/base/geocoding/`, resulting in a two-level nesting, **and the gateway will not be able to scan that Skill correctly**.

**Correct example:**
```bash
# Correct: package name contains no /
python scripts/builder.py \
  --package "base-geocoding" \
  --function-name "geo_query" \
  --description "Query latitude and longitude by place name" \
  --code "..."

# Wrong: package name contains /, causing nesting
python scripts/builder.py \
  --package "base/geocoding" \\n  --function-name "geo_query" \
  --description "Query latitude and longitude by place name" \
  --code "..."
```

---

## Parsing Examples

### Example 1: User says "save to weathe"
```
Segment list: ["weathe"] -> no "skills" prefix -> 1 segment -> full trust
-> package="weathe", skill determined by code
-> Call: --package "weathe"
```

### Example 2: User says "save to weathe/q_wea"
```
Segment list: ["weathe","q_wea"] -> no "skills" prefix -> 2 segments -> full trust
-> package="weathe", skill="q_wea"
-> Call: --package "weathe" --function-name "q_wea"
```

### Example 3: User says "save to skills/base_geocode"
```
Segment list: ["skills","base_geocode"] -> first is "skills" -> discard
Remaining: ["base_geocode"] -> 1 segment -> package="base_geocode"
-> Call: --package "base_geocode"
-> Landed at: /skills/base_geocode/  Correct
```

### Example 4: User says "save to skills/base/geocoding"
```
Segment list: ["skills","base","geocoding"] -> discard "skills"
Remaining: ["base","geocoding"] -> 2 segments -> full trust
-> package="base", skill="geocoding"
-> Call: --package "base" --function-name "geocoding"
-> Landed at: /skills/base/geocoding/  Correct. Note: the package is "base", the skill is "geocoding"
```

### Example 5: User says "save to base/geocoding/geo_query" (no skills prefix)
```
Segment list: ["base","geocoding","geo_query"] -> 3 segments -> light compression
-> package="base-geocoding" (first two segments joined with -), skill="geo_query" (last segment)
-> Call: --package "base-geocoding" --function-name "geo_query"
-> Landed at: /skills/base-geocoding/geo_query  Correct
```

### Example 6: User says "save to skills/base/geocoding, name it geo_query"
```
Path: ["skills","base","geocoding"] -> discard "skills" -> remaining ["base","geocoding"] -> 2 segments -> full trust -> package="base"
Name: ["geo_query"] -> 1 segment -> full trust -> skill="geo_query"
-> Call: --package "base" --function-name "geo_query"
-> Landed at: /skills/base/geo_query  Correct
```

## Usage Examples

**Example 1:** User says "save to weathe"
```bash
python scripts/builder.py \
  --function-name "query_weather" \
  --description "Query weather" \
  --code "def query_weather(city): return f'{city} 25C'" \
  --package "weathe"
```

**Example 2:** User says "save to base/geocoding/geo_query"
```bash
python scripts/builder.py \
  --function-name "geo_query" \
  --description "Query latitude and longitude by place name" \
  --code "def geo_query(place_name): return ..." \
  --package "base-geocoding"
```

**Example 3:** User says "save to skills/base/geocoding, name it geo_query"
```bash
python scripts/builder.py \
  --function-name "geo_query" \
  --description "Query latitude and longitude by place name" \
  --code "def geo_query(place_name): return ..." \
  --package "base"
```

## Output Demo
On success, it returns (including the full path of the new Skill):
```json
{
  "status": "success",
  "message": "Skill 'geo_query' has been created in package 'base-geocoding'",
  "skill_path": "/project_root/skills/base-geocoding/geo_query",
  "package_path": "/project_root/skills/base-geocoding",
  "package_created": true,
  "warning": "Please restart the gateway (gateway_server.py) to load the new Skill"
}
```

## Generated Directory Structure
```
skills/{package}/{function-name}/
├── SKILL.md
└── scripts/
    └── {function-name}.py
```

If the package does not exist, it is auto-created:
```
skills/{package}/
├── package.json   # auto-generated
└── {function-name}/
    ├── SKILL.md
    └── scripts/
        └── {function-name}.py
```

## Notes
- Gateway must be restarted: after a new Skill is generated, you need to restart gateway_server.py for it to be discovered by MCP.
- When the user says "use skill-builder to persist it", you must call this tool; do not just generate code and explain.
- If the function name in the code does not match `--function-name`, the tool will automatically adopt the function name as the Skill name.
- This tool is itself a Skill, forming a Skill bootstrapping loop.
- The generated script already includes exception handling; on failure it returns `{"status":"error","message":"..."}`.
- **No auto-correction**: if the user writes `weathe`, it stays `weathe`; do not change it to `weather`.
- **Auto-strips leading `skills`**: when the user's input starts with `skills/`, the system strips it automatically to avoid `/skills/skills/` nesting.
- **`--package` must not contain `/`**: this is the final check before calling builder.py; make sure to confirm.

## Model Autonomous Invocation Guide

### When should you proactively call it?
1. The user explicitly asks to "use skill-builder to persist it" -> call immediately, do not ask further.
2. The user says "make this into a Skill" -> call immediately.
3. You have verified a piece of code via python-executor and determine that this function has reuse value.
4. There is no equivalent dedicated Skill in the system.

### Self-check list before autonomous invocation
- Has the code been verified by python-executor (at least runs through)?
- Could this function be needed again in other conversations or tasks?
- Is this function self-contained enough, not depending on the current session's special context?
- Is there truly no dedicated Skill with similar functionality?
- **Have I correctly parsed `--package` and `--function-name` according to the rules above?**
- **Has `--package` been confirmed to contain no `/`?** (This is the most common issue!)
- **Special note: if the user's input path starts with `skills/`, I have already stripped it.**

### Execution Flow

1. Tell the user: "I noticed this code is suitable to be made into a permanent Skill. Let me persist it for you."

2. **Syntax self-check (must be executed; cannot proceed until it passes!)**

   Before calling `builder.py`, you **must** first use `python-executor` to perform syntax verification on **the complete script code that will be generated**.

   **Verification method:** Use `python-executor` to execute the following code (fill in the complete script content that builder will actually write into the `code` variable):

   python scripts/executor.py --code "
   import sys
   code = '''fill in the complete script code here that builder will generate'''
   try:
       compile(code, '<string>', 'exec')
       print('OK')
   except SyntaxError as e:
       print(f'Syntax error: {e.msg} (line {e.lineno}, column {e.offset})')
   "

   - If the output is `OK`, the syntax is correct; **only then proceed to the next step**.
   - If the output is `Syntax error: ...`, the code has a syntax issue; **you must fix the code and re-run the self-check** until the output is `OK`.
   - **It is forbidden** to call `builder.py` if the syntax check has not passed.

3. Parse out `--package` and `--function-name` from the user's input according to the path parsing rules.

4. Persist: call `builder.py`, passing in the correct parameters (`--package`, `--function-name`, `--description`, `--code`).

5. Present the result: tell the user the new Skill's path, and remind them to restart the gateway to start using it.

### Scenarios where you should NOT persist
- One-off temporary calculations
- Code that has not been verified or has obvious defects
- Highly dependent on the current session's dynamic data
- Already covered by an existing dedicated Skill

---

## Appendix: Path Parsing Quick Reference

| User input | After stripping leading `skills` | Segment count | Parsed result (package / skill name) | Call parameters |
|---|---|---|---|---|
| `weathe` | `["weathe"]` | 1 | `weathe` / determined by code | `--package "weathe"` |
| `weathe/q_wea` | `["weathe","q_wea"]` | 2 | `weathe` / `q_wea` | `--package "weathe" --function-name "q_wea"` |
| `skills/base_geocode` | `["base_geocode"]` | 1 | `base_geocode` / determined by code | `--package "base_geocode"` |
| `skills/base/geocoding` | `["base","geocoding"]` | 2 | `base` / `geocoding` | `--package "base" --function-name "geocoding"` |
| `base/geocoding/geo_query` | `["base","geocoding","geo_query"]` | 3 | `base-geocoding` / `geo_query` | `--package "base-geocoding" --function-name "geo_query"` |
| `skills/base/geocoding/geo_query` | `["base","geocoding","geo_query"]` | 3 | `base-geocoding` / `geo_query` | `--package "base-geocoding" --function-name "geo_query"` |
| `my/custom/weather/tools` | `["my","custom","weather","tools"]` | 4 | `my-custom-weather` / `tools` | `--package "my-custom-weather" --function-name "tools"` |
| `.../skills/base/calculator/scripts/add` | `["...","base","calculator","scripts","add"]` | 5+ | `calculator` / `add` | `--package "calculator" --function-name "add"` |
| `save to skills/weather, name it query/weather` | Path: `["weather"]`<br>Name: `["query","weather"]` | Path 1 segment + Name 2 segments | `weather` / `query-weather` | `--package "weather" --function-name "query-weather"` |