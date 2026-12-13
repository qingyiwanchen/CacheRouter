#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tool_selector_base.py - Tool Selector (keyword inclusion matching + tool name weight)
- Match keywords in tool names/descriptions/parameters based on the user query
- Tool names themselves have higher matching weight
- Guarantee at least top_k tools are returned (fallback mechanism)
- DEBUG is controlled by the TOOL_SELECTOR_DEBUG environment variable
- USE_SKILL_MD_DESCRIPTION environment variable controls whether SKILL.md long descriptions participate in matching
"""
import json
import os
import re
import sys
from pathlib import Path
from typing import List, Optional, Set, Dict, Any

# ==========================================
# 1. Path Configuration
# ==========================================
BASE_DIR = Path(__file__).resolve().parents[1]
INDEX_DIR = BASE_DIR / "tool_index"

# DEBUG is controlled by the environment variable (no need to modify code)
DEBUG = os.environ.get("TOOL_SELECTOR_DEBUG", "false").lower() in ("true", "1", "yes")

# ---------- Whether to use SKILL.md long descriptions (supports environment variable override) ----------
USE_SKILL_MD_DESCRIPTION = os.environ.get("USE_SKILL_MD_DESCRIPTION", "true").lower() == "true"


# ==========================================
# 2. Load All Indexes
# ==========================================
def load_all_indexes() -> Dict[str, Dict[str, Any]]:
    """Load all JSON files under tool_index/ and merge the tools objects"""
    if not INDEX_DIR.exists():
        return {}

    merged = {}
    for json_file in INDEX_DIR.glob("*.json"):
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                tools_obj = data.get("tools")
                if tools_obj and isinstance(tools_obj, dict):
                    merged.update(tools_obj)
        except Exception as e:
            print(f"[WARN] Failed to read index file {json_file.name}: {e}", file=sys.stderr)

    if DEBUG:
        print(f"[DEBUG] Loaded a total of {len(merged)} tool indexes")
    return merged


# ==========================================
# 3. Tokenization and Keyword Extraction
# ==========================================
def tokenize(text: str) -> List[str]:
    """Simple tokenization: extract Chinese, English, and numbers.
    Underscores are separators too, so package-prefixed names like
    `test-new__python-executor__executor` yield `python`/`executor` tokens."""
    if not text or not isinstance(text, str):
        return []
    text = re.sub(r'[^a-zA-Z0-9\u4e00-\u9fa5]', ' ', text)
    return [w for w in text.split() if len(w) > 0]


def build_search_text(tool_name: str, meta: Dict[str, Any]) -> str:
    """
    Build the search text for a tool. The tool name is placed first (giving it higher weight).
    Determines whether to include skill_md_description based on USE_SKILL_MD_DESCRIPTION.
    """
    parts = []

    # 1. Tool name (placed first, highest weight)
    parts.append(tool_name)

    # 2. Description (short)
    desc = meta.get("description", "")
    if desc:
        parts.append(desc)

    # 3. If the flag is enabled, include the SKILL.md long description
    if USE_SKILL_MD_DESCRIPTION:
        skill_md_desc = meta.get("skill_md_description", "")
        if skill_md_desc:
            parts.append(skill_md_desc)

    # 4. Parameter names + parameter descriptions
    for pname, pdesc in meta.get("params", {}).items():
        parts.append(pname)
        parts.append(str(pdesc))

    # 5. Module docstring
    module_doc = meta.get("module_docstring", "")
    if module_doc:
        parts.append(module_doc)

    # 6. Function names + function docstrings
    for func_name, func_doc in meta.get("functions", {}).items():
        parts.append(func_name)
        parts.append(str(func_doc))

    return " ".join(parts)


# ==========================================
# 4. Core Search Function
# ==========================================
def select_tools(
    query: str,
    all_tools: List[Any],
    top_k: int,
    exclude_names: Optional[Set[str]] = None,
    debug: bool = False
) -> List[Any]:
    """
    Select the top_k tools from all_tools that are most relevant to the query.
    Strategy: keyword matching (inclusion match), sorted by hit count.
    Guarantees at least top_k tools are returned (fallback mechanism).
    """
    # If a debug parameter was passed, temporarily override the global DEBUG
    effective_debug = debug or DEBUG

    # ---- Basic validation ----
    if not all_tools or top_k <= 0:
        return []

    exclude_set = set(exclude_names) if exclude_names else set()
    available_tools = [t for t in all_tools if getattr(t, "name", None) not in exclude_set]

    if not available_tools:
        return []

    if not query or not isinstance(query, str):
        return available_tools[:top_k]

    # ---- Load indexes ----
    index = load_all_indexes()
    if not index:
        if effective_debug:
            print("[DEBUG] Index is empty, returning the first {} available tools".format(top_k))
        return available_tools[:top_k]

    # ---- Tokenize query ----
    query_tokens = set(tokenize(query))
    if not query_tokens:
        return available_tools[:top_k]

    if effective_debug:
        print(f"[DEBUG] Query tokens: {query_tokens}")
        print(f"[DEBUG] Available tool count: {len(available_tools)}")

    # ---- Calculate match scores for each tool ----
    scored = []
    for tool in available_tools:
        tool_name = getattr(tool, "name", None)
        if not tool_name:
            continue

        meta = index.get(tool_name)
        if not meta:
            if effective_debug:
                print(f"[DEBUG] Index not found: {tool_name}")
            continue

        # Build search text (determine whether to include long description based on flag)
        search_text = build_search_text(tool_name, meta)
        doc_tokens = set(tokenize(search_text))
        name_tokens = set(tokenize(tool_name))

        if not doc_tokens:
            scored.append((tool, 0))
            continue

        # Inclusion match score. Tool-name token hits are weighted much higher than
        # description/doc hits, so an explicit tool name (e.g. "python-executor")
        # outranks tools that only share a generic verb like "compute".
        matched_name = len(query_tokens & name_tokens)
        matched_desc = len(query_tokens & doc_tokens)
        score = (matched_name * 5 + matched_desc) / len(query_tokens) if query_tokens else 0

        if effective_debug and score > 0:
            print(f"[DEBUG] {tool_name}: name {matched_name} desc {matched_desc} -> {score:.2f}")

        scored.append((tool, score))

    # ---- Sort by score descending ----
    scored.sort(key=lambda x: x[1], reverse=True)

    # ---- Extract results (score > 0) ----
    result_tools = [tool for tool, score in scored if score > 0]

    # ---- If results are fewer than top_k, fill in from available tools in name order ----
    if len(result_tools) < top_k:
        if effective_debug:
            print(f"[DEBUG] Results are fewer than {top_k}, filling in from all available tools")

        selected_names = {t.name for t in result_tools}
        sorted_all = sorted(available_tools, key=lambda t: getattr(t, "name", ""))

        for tool in sorted_all:
            if len(result_tools) >= top_k:
                break
            name = getattr(tool, "name", None)
            if name and name not in selected_names:
                result_tools.append(tool)
                selected_names.add(name)

    # ---- Final deduplication ----
    seen = set()
    unique_tools = []
    for t in result_tools:
        name = getattr(t, "name", None)
        if name and name not in seen:
            seen.add(name)
            unique_tools.append(t)

    return unique_tools[:top_k]


# ==========================================
# 5. CLI Test
# ==========================================
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Test tool selector")
    parser.add_argument("--query", required=True, help="Test query term")
    parser.add_argument("--top-k", type=int, default=5, help="Number of tools to return")
    parser.add_argument("--debug", action="store_true", help="Enable debug output")
    args = parser.parse_args()

    class MockTool:
        def __init__(self, name):
            self.name = name

    index = load_all_indexes()
    if not index:
        print("Error: tool_index/ directory is empty or does not exist")
        sys.exit(1)

    mock_tools = [MockTool(name) for name in index.keys()]
    print(f"Query: {args.query}")
    print(f"Candidate tools: {len(mock_tools)}")

    selected = select_tools(args.query, mock_tools, args.top_k, debug=args.debug)

    print(f"\nMatch results (Top-{args.top_k}):")
    if selected:
        for tool in selected:
            print(f"  - {tool.name}")
        print(f"\nTotal matched: {len(selected)} tools")
    else:
        print("  (No match)")