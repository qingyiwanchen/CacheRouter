#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Common functions library for the agent harness.
"""

import sys
import json
import re
import sqlite3
import pickle
from datetime import datetime
from typing import List, Any, Optional

def SafePrint(text: str) -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode(sys.stdout.encoding or 'gbk', errors='replace').decode(sys.stdout.encoding or 'gbk'))

def BuildDeepseekTools(tools: List[Any]) -> List[dict]:
    return [{"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.inputSchema}} for t in tools]

def ExtractStatus(text: str) -> str:
    match = re.search(r'\[STATUS:\s*(DIRECT_ANSWER|NEED_TOOLS)\s*\]', text, re.IGNORECASE)
    return match.group(1).upper() if match else ''

def LogResult(text: str, also_print: bool = True) -> None:
    if also_print:
        SafePrint(text)
    try:
        with open("out.log", "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except Exception:
        pass

def BasicBackground() -> tuple:
    
    Performance_enhancing_prompts = (
        "You are a helpful software engineer assistant. We need to follow this style for all internal reasoning (chain-of-thought):\n\n"
        "- we need to ... / we need ... is the core pattern. Either can open any sentence, not only the first. We need one concrete action per sentence.\n"
        "- Interleave modal verbs: I'll (next action). I can (viable option). I need (what must be done). I should (what ought to be done). I will (committed step).\n"
        "- Avoid let me .... We need to prefer we need to ... / we need ... for opening steps.\n"
        "- Short and colloquial. We need one sentence per step, decision-level summaries only, we / I perspective.\n"
        "- Classify every task first. We need to pick a stable end: build (produce, verify, fix). fix (read, locate, minimal change, verify). weak (classify first, then build or fix).\n"
        "- Think tag. We need each reasoning step written inside the thinking tag: <think>we need to ...</think>.\n"
        "- After completing your final answer, you may append a brief 'Reasoning summary' section (under a `## Reasoning` heading) that lists the key decision steps you took. Keep it high-level and concise; do not expose the full internal chain-of-thought or raw `<think>` content.\n"
        "- Scope. We need this to shape reasoning only. Final replies follow the user's language and tone, except the optional reasoning summary which may be in the same language."
    )
    
    agent_bg = {
        "capability": "You can assist users with various tasks by calling tools step by step as needed",
        "decision_rule": "Prefer direct answers; if uncertain, say 'I don't know' rather than fabricating.",
        "response_guideline": ("Decide on detail level autonomously: "
            "If the user asks about facts, time, or simple judgments, respond concisely in 1-3 sentences; "
            "if it involves comparison, analysis, or multi-step operations, provide thorough, detailed answers (with data and background).")
    }
    user_bg = {
        "title": "Respected User",
        "identity": "Teacher",
        "city": "Beijing",
        "workplace": "Science Building, Shahe Campus, Beijing University of Posts and Telecommunications",
    }
    status_rules = (
        "\n\n[Status Marking Rules]\n"
        "At the end of each response, add exactly one of the following status markers based on the situation:\n"
        "- If you need to rely on external systems (whether for query or action), do not ask - call the tool directly and append [STATUS: NEED_TOOLS]\n"
        "- If you can answer completely based on your own knowledge without using tools, append [STATUS: DIRECT_ANSWER]\n"
        "Note: The marker must be placed at the very end of the response."
        "\n\n[Decision Rules After Tool Calls]\n"
        "After each tool call and receiving the result, follow these steps:\n"
        "1. Review the user's **original question** and ask yourself: is the information obtained sufficient to fully answer the user?\n"
        "2. If **sufficient**, organize the tool-returned data, provide a complete natural-language answer, and append [STATUS: DIRECT_ANSWER]\n"
        "3. If **not sufficient** and you clearly know what else is needed, continue calling tools and append [STATUS: NEED_TOOLS]\n"
        "\nKey judgment criteria:\n"
        "- Successful tool execution only means that tool ran successfully, not that the entire task is complete.\n"
        "- You must distinguish between 'intermediate steps' and 'final results':\n"
        "  - If the tool returns exactly the answer the user wants, the task is complete, then append [STATUS: DIRECT_ANSWER]\n"
        "  - If the tool returns only intermediate data that still needs further processing or query, the task is not yet complete, then append [STATUS: NEED_TOOLS]\n"
        "- After receiving a tool result, you must make a judgment based on that result."
    )
    system_prompt = (
        f"{agent_bg['capability']}. "
        f"{agent_bg['decision_rule']} "
        f"{agent_bg['response_guideline']} "
        f"The user is a {user_bg['identity']}, addressed as {user_bg['title']}, resides in {user_bg['city']}, "
        f"works at {user_bg['workplace']}."
        + status_rules
    )
    basic_background_dict = {
        "system_prompt": system_prompt,
        "agent": agent_bg,
        "user": user_bg
    }
    return Performance_enhancing_prompts + system_prompt, basic_background_dict

def CheckTerminate(text: str) -> Optional[str]:
    pattern = r'\[STATUS:\s*(NEED_TOOLS|DIRECT_ANSWER)\s*\]'
    matches = re.findall(pattern, text, re.IGNORECASE)
    if not matches:
        return 'NEED_TOOLS'
        # return None
    upper_matches = [m.upper() for m in matches]
    if 'NEED_TOOLS' in upper_matches:
        return 'NEED_TOOLS'
    elif 'DIRECT_ANSWER' in upper_matches:
        return 'DIRECT_ANSWER'
    return 'NEED_TOOLS'
    # return None

def extract_all_status(text: str) -> List[str]:
    pattern = r'\[STATUS:\s*(NEED_TOOLS|DIRECT_ANSWER)\s*\]'
    matches = re.findall(pattern, text, re.IGNORECASE)
    return [m.upper() for m in matches]

def clean_answer(text: str) -> str:
    return re.sub(r'\[STATUS:\s*(NEED_TOOLS|DIRECT_ANSWER)\s*\]', '', text, flags=re.IGNORECASE).strip()

def format_status_display(text: str) -> str:
    all_status = extract_all_status(text)
    if not all_status:
        return "No status marker"
    final = CheckTerminate(text)
    if final is None:
        final = "No final status"
    status_str = "".join(f"[STATUS: {s}]" for s in all_status)
    return f"{status_str} -> [STATUS: {final}]"

def extract_final_answer(messages):
    for msg in reversed(messages):
        if msg.get("role") == "assistant" and msg.get("content"):
            return msg["content"]
    return ""

def LogStateChange(step: str, status: str, detail: str = ""):
    LogResult(f"[STATE] {step} -> {status}" + (f" ({detail})" if detail else ""), also_print=False)

def get_city_time(city: str, fmt: str = '%Y-%m-%d %H:%M:%S') -> list:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    CITY_MAP = {
        'beijing':   {'tz': 'Asia/Shanghai',     'label': 'Beijing Time'},
        'shanghai':  {'tz': 'Asia/Shanghai',     'label': 'Shanghai Time'},
        'tokyo':     {'tz': 'Asia/Tokyo',        'label': 'Tokyo Time'},
        'newyork':   {'tz': 'America/New_York',  'label': 'New York Time'},
        'london':    {'tz': 'Europe/London',     'label': 'London Time'},
        'paris':     {'tz': 'Europe/Paris',      'label': 'Paris Time'},
        'sydney':    {'tz': 'Australia/Sydney',  'label': 'Sydney Time'},
    }
    city_lower = city.lower()
    if city_lower not in CITY_MAP:
        raise ValueError(f"Unknown city: {city}, available cities: {', '.join(CITY_MAP.keys())}")
    info = CITY_MAP[city_lower]
    tz = ZoneInfo(info['tz'])
    now = datetime.now(tz)
    time_str = now.strftime(fmt)
    return [info['label'], time_str]

def build_compressed_context(messages, max_rounds=3, max_tool_summary=5):
    """
    Extract the most recent `max_rounds` dialogue rounds and key facts from the most recent tool returns
    from `messages`, producing a short summary (no more than 800 characters) for the sub-model.
    """
    if not messages:
        return "(No history)"
    context_parts = []
    # 1. Collect recent user questions and assistant responses
    user_assistant_pairs = []
    temp = []
    for msg in reversed(messages):
        if msg.get("role") == "user" and len(temp) == 0:
            temp.append(("user", msg.get("content", "")))
        elif msg.get("role") == "assistant" and len(temp) == 1:
            temp.append(("assistant", msg.get("content", "")))
            if len(user_assistant_pairs) < max_rounds:
                user_assistant_pairs.append(temp)
                temp = []
    user_assistant_pairs.reverse()
    for pair in user_assistant_pairs[-max_rounds:]:
        _, user_q = pair[0]
        _, assistant_a = pair[1]
        context_parts.append(f"User asked: {user_q[:200]}")
        context_parts.append(f"You answered: {assistant_a[:200]}")

    # 2. Extract key facts from recent tool calls
    tool_facts = []
    for msg in reversed(messages):
        if msg.get("role") == "tool" and len(tool_facts) < max_tool_summary:
            content = msg.get("content", "")
            try:
                data = json.loads(content)
                if isinstance(data, dict) and "result" in data:
                    fact = str(data["result"])[:150]
                else:
                    fact = content[:150]
            except:
                fact = content[:150]
            tool_facts.append(fact)
    if tool_facts:
        context_parts.append("Key data from recent tools: " + "; ".join(tool_facts))

    full_context = "\n".join(context_parts)
    if len(full_context) > 800:
        full_context = full_context[:800] + "..."
    return full_context


# ========== Session Persistence (using pickle + SQLite BLOB, lossless storage) ==========

DB_PATH = "sessions.db"

def init_db():
    """Initialize the database table (BLOB type, stores pickle binary)."""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    full_history BLOB,
                    compressed_history BLOB,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
    except Exception as e:
        SafePrint(f"[WARN] Database initialization failed: {e}")

def save_session(session_id: str, full_history: list, compressed_history: list):
    """Save session (pickle serialized as BLOB)."""
    try:
        full_blob = pickle.dumps(full_history, protocol=pickle.HIGHEST_PROTOCOL)
        comp_blob = pickle.dumps(compressed_history, protocol=pickle.HIGHEST_PROTOCOL)
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                "REPLACE INTO sessions (session_id, full_history, compressed_history, updated_at) VALUES (?, ?, ?, ?)",
                (session_id, full_blob, comp_blob, datetime.now())
            )
    except Exception as e:
        SafePrint(f"[WARN] Session save failed ({session_id}): {e}")

def load_session(session_id: str):
    """Load session (deserialize from BLOB)."""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.execute(
                "SELECT full_history, compressed_history FROM sessions WHERE session_id = ?",
                (session_id,)
            )
            row = cursor.fetchone()
            if row:
                try:
                    full_hist = pickle.loads(row[0])
                    comp_hist = pickle.loads(row[1])
                    return full_hist, comp_hist
                except Exception as e:
                    SafePrint(f"[WARN] Session {session_id} deserialization failed: {e}")
                    return None, None
    except Exception as e:
        SafePrint(f"[WARN] Session load failed ({session_id}): {e}")
    return None, None

# ===== Clean function: remove isolated surrogates, keep valid pairs (protect Emoji) =====
def clean_surrogate(obj):
    """
    Recursively clean strings: remove isolated surrogate code points,
    but preserve valid surrogate pairs (to protect Emoji).
    """
    if isinstance(obj, str):
        res = []
        i = 0
        n = len(obj)
        while i < n:
            code = ord(obj[i])
            if 0xD800 <= code <= 0xDBFF:          # high surrogate
                if i + 1 < n and 0xDC00 <= ord(obj[i+1]) <= 0xDFFF:
                    # valid pair, keep both
                    res.append(obj[i])
                    res.append(obj[i+1])
                    i += 2
                else:
                    # isolated high, drop
                    i += 1
            elif 0xDC00 <= code <= 0xDFFF:        # low surrogate
                # If it follows a high surrogate, it was already kept in the previous branch.
                # Otherwise it's an isolated low, just drop it.
                i += 1
            else:
                res.append(obj[i])
                i += 1
        return ''.join(res)
    elif isinstance(obj, dict):
        # Only clean values; keys generally do not contain surrogate pairs.
        # If you need to clean keys as well, change to {clean_surrogate(k): clean_surrogate(v) ...}
        return {k: clean_surrogate(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [clean_surrogate(item) for item in obj]
    else:
        return obj