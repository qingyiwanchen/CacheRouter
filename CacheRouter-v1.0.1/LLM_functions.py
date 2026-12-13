# -*- coding: utf-8 -*-
"""
LLM interaction functions (decoupled from main client)
Contains LLM calls, tool pre-filtering, execution loop, etc.
"""
import asyncio
import json
import sys
import re
import time
import random
import requests
from common_functions import (
    SafePrint, LogResult, BuildDeepseekTools, ExtractStatus,
    BasicBackground, CheckTerminate, extract_final_answer, LogStateChange, clean_answer,
    extract_all_status, format_status_display,
    build_compressed_context, clean_surrogate,
)
from tool_selectors.tool_selector_base import select_tools
from pathlib import Path

# ── Experiment tracker import ──
_TRACKER_SCRIPTS = Path(__file__).resolve().parent / "skills" / "base" / "experiment-metrics" / "scripts"
if str(_TRACKER_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_TRACKER_SCRIPTS))
from _tracker_core import tracker

# ---------- Global Configuration ----------
#MAX_ROUNDS_PER_QUERY = [5, 24]
MAX_ROUNDS_PER_QUERY = [15, 24]
#INITIAL_TOP_K = 5   
INITIAL_TOP_K = 5                  # Number of tools returned by pre-selection (applied to both main model and router)
MAX_INTERNAL_ROUTER_PER_ROUND = 3     # Max number of INTERNAL_ROUTER calls allowed per round

# ---------- INTERNAL_ROUTER Access Control Lists ----------
# These lists control which tools the internal router (sub-model) is allowed to see and use.
# The filtering pipeline follows this order:
#   1. Blacklist (hard block)   – absolute forbidden, highest priority
#   2. Whitelist (hard allow)   – restricts to a subset, if non-empty
#   3. Pre-selection & Top-K    – rank by relevance and take top K (INITIAL_TOP_K)
#   4. Yellowlist (soft avoid)  – prefer to exclude, but fallback to top1 if empty
#
# Blacklist: Tools that the router is absolutely forbidden to call, even if they match the query.
#            If a tool appears here, it will be removed regardless of whitelist/yellowlist.
ROUTER_BLACKLIST = [
    "computer-program__file-operator__file_operator"  # Example: prevent router from manipulating files directly
]

# Whitelist: If non-empty, the router can ONLY use tools whose names contain any of these patterns.
#            Empty list (default) means no restriction (all tools allowed after blacklist).
ROUTER_WHITELIST = []   # e.g., ["weather", "rag"] to restrict router to weather and RAG tools only

# Yellowlist: User-defined soft-avoid list. The router will try to avoid these tools if possible,
#             but if all top-K candidates are in the yellowlist, it will fallback to the top1.
#             This list is combined with the main model's tool list (all_tools) internally.
ROUTER_YELLOWLIST = []   # e.g., ["code_runner"] to avoid code execution tools

GLOBAL_SYSTEM_PROMPT, _ = BasicBackground()

# ---------- API Key ----------
try:
    from apikey import deepseek_apikey
except ImportError:
    deepseek_apikey = None
    SafePrint("Warning: apikey.py not found, please set DEEPSEEK_API_KEY environment variable", file=sys.stderr)


# ---------- Extra System Prompt ----------
extra_instruction = (
    "\n\nYou have access to a general-purpose external capability tool...\n"
    "Do not explain the tool usage; just respond normally and append the marker.\n"
    "When you need to rely on external systems, you MUST break down the user's problem into at least two sub-tasks, provide a clear step-by-step reasoning outline, and explicitly analyze which parts require external calls and which you can answer from your own knowledge.\n"
    "[Hard Rule] If the user explicitly names a specific tool (e.g. weather_location, rag-search-test1, python-executor, run_Solve_HH, run_Solve_Lorentz, file-operator, code-runner) or says 'call/use a tool', you MUST append [STATUS: NEED_TOOLS] at the end of your response — never [STATUS: DIRECT_ANSWER] for such requests."
)

# ---------- Generic tool (dedicated to first round only, observed but not called) ----------
tool_which_would_be_used = [{
    "type": "function",
    "function": {
        "name": "TOOL_WHICH_WOULD_BE_USED",
        "description": "Placeholder for general external capability. Represents any operation that can be performed via external tools or code execution, including but not limited to:\n- Fetching real-time/dynamic data (weather, stock prices, news, geolocation, order status, etc.)\n- Executing Python code (calculations, text processing, network requests, etc.)\n- Reading/writing files (text, JSON, CSV, etc.)\n- Calling external APIs\n- Automating tasks (scheduled jobs, data processing, report generation, etc.)\nThis tool is a unified representative of all external capabilities. In the first round you only need to judge whether external systems are needed; the specific tool calls are handled automatically by the subsequent pipeline, and you do not need to worry about the details.",
        "parameters": {
            "type": "object",
            "properties": {
                "intent_summary": {
                    "type": "string",
                    "description": "Briefly summarize the external dynamic content the user needs to query (only the intent, no need to precisely extract parameter values)."
                }
            },
            "required": ["intent_summary"]
        }
    }
}]

# ============== General intelligent routing tool, placed at the end of tools to implement progressive disclosure =============
progressive_disclosure = {
    "type": "function",
    "function": {
        "name": "INTERNAL_ROUTER",
        "description": "Call this tool when you need external data or perform complex operations (e.g., querying real-time information, searching, computing, etc.). It will automatically analyze your request, select the appropriate internal skill, and return the result.",
        "parameters": {
            "type": "object",
            "properties": {
                "intent_summary": {
                    "type": "string",
                    "description": "Describe in one sentence the task you need to complete, including key entities and actions (e.g., 'Query tomorrow's weather in Beijing')."
                }
            },
            "required": ["intent_summary"]
        }
    }
}

# ---------- Retry mechanism (final fixed version) ----------
def post_with_retry(url, headers, json_payload, max_retries=3, timeout=60):
    """
    POST request retry with exponential backoff + jitter.
    - Request body is left untouched (no cleaning) to preserve cache key.
    - On successful response, automatically cleans the entire response body (removes isolated surrogates, keeps valid pairs).
    """
    # ---- 1. Serialize to JSON (ensure_ascii=True escapes non-ASCII) ----
    try:
        json_str = json.dumps(json_payload, ensure_ascii=True)
    except Exception as e:
        raise Exception(f"JSON serialization failed: {e}")

    # ---- 2. Set headers ----
    if headers is None:
        headers = {}
    if "Content-Type" not in headers:
        headers = headers.copy()
        headers["Content-Type"] = "application/json"

    resp = None
    for attempt in range(max_retries):
        try:
            resp = requests.post(url, data=json_str, headers=headers, timeout=timeout)

            # Success (2xx)
            if 200 <= resp.status_code < 300:
                if not resp.text or not resp.text.strip():
                    raise Exception("API returned empty response body")
                # ---- 3. Clean response body (only response, does not affect request cache) ----
                try:
                    data = resp.json()                         # parse to dict
                    cleaned_data = clean_surrogate(data)       # recursively clean all strings
                    cleaned_json_str = json.dumps(cleaned_data, ensure_ascii=True)
                    resp._content = cleaned_json_str.encode('utf-8')  # replace internal content
                except Exception as e:
                    # If response is not JSON or cleaning fails, just print warning, do not affect main flow
                    SafePrint(f"[WARN] Response cleaning failed: {e}")
                return resp

            # Client errors (4xx, except 429) - do not retry
            if 400 <= resp.status_code < 500 and resp.status_code != 429:
                raise Exception(f"HTTP {resp.status_code}: {resp.text}")

            # 429 or 5xx - prepare for retry
            if attempt == max_retries - 1:
                break
            sleep_time = (2 ** attempt) + random.uniform(0, 1)
            SafePrint(f"[Retry] Attempt {attempt+1} failed (status {resp.status_code}), retrying in {sleep_time:.2f}s...")
            time.sleep(sleep_time)

        except (requests.ConnectionError, requests.Timeout) as e:
            if attempt == max_retries - 1:
                break
            sleep_time = (2 ** attempt) + random.uniform(0, 1)
            SafePrint(f"[Retry] Network error: {e}, retrying in {sleep_time:.2f}s...")
            time.sleep(sleep_time)

    # ---- Retries exhausted, raise exception ----
    if resp is None:
        raise Exception(f"Request failed after {max_retries} retries: no network response")
    else:
        raise Exception(f"Request failed after {max_retries} retries, status: {resp.status_code}")

# ---------- Helper: ensure messages don't end with orphaned tool_calls ----------
def _ensure_no_orphan_tool_calls(messages_list):
    """
    If the last assistant message has tool_calls but no corresponding tool responses,
    insert placeholder error tool responses to fix the message sequence.
    Avoids HTTP 400: 'An assistant message with tool_calls must be followed
    by tool messages responding to each tool_call_id'.
    """
    if not messages_list:
        return messages_list
    last = messages_list[-1]
    if last.get("role") == "assistant" and last.get("tool_calls"):
        for tc in last["tool_calls"]:
            messages_list.append({
                "role": "tool",
                "tool_call_id": tc.get("id", ""),
                "content": json.dumps({
                    "status": "error",
                    "message": "Tool call was superseded by subsequent re-planning. The assistant should proceed with available data."
                })
            })
    return messages_list

# ---------- First-round inference ----------
async def first_round_inference(messages):
    """
    First round: normal answer + self-judgment, append status marker at the end.
    Requires that the first message in `messages` is already the System Prompt (FIRST_ROUND_SYSTEM).
    Mounts tool_which_would_be_used with tool_choice: "none".
    Returns: {"status": "direct_answer", "first_answer": str} or {"status": "need_tool", "first_answer": str}
    """
    url = "https://api.deepseek.com/chat/completions"
    headers = {"Authorization": f"Bearer {deepseek_apikey}", "Content-Type": "application/json"}

    payload = {
        "model": "deepseek-v4-flash",
        "messages": messages,
        "tools": tool_which_would_be_used,
        "tool_choice": "none",
    }

    try:
        response = post_with_retry(url, headers, payload, max_retries=3, timeout=60)
        data = response.json()
        # Record tokens
        if "usage" in data:
            tracker.record_token_usage(
                total_tokens=data["usage"].get("total_tokens", 0),
                prompt_tokens=data["usage"].get("prompt_tokens", 0),
                completion_tokens=data["usage"].get("completion_tokens", 0),
            )
    except Exception as e:
        tracker.record_first_round("error")
        return {"status": "error", "message": str(e)}

    if "choices" not in data or not data["choices"]:
        tracker.record_first_round("error")
        return {"status": "error", "message": "API response format error"}

    first_answer = data["choices"][0]["message"]["content"] or ""
    status = CheckTerminate(first_answer)
    if status == "NEED_TOOLS":
        tracker.record_first_round("need_tool")
        return {"status": "need_tool", "first_answer": first_answer}
    else:
        tracker.record_first_round("direct_answer")
        return {"status": "direct_answer", "first_answer": first_answer}

# ---------- Tool pre-selection (observation only) ----------
def DoToolPreSelection(user_query, first_answer, all_tools):
    LogResult("\n--- Running tool pre-selection ---", also_print=True)
    enhanced_query = user_query + "\n" + first_answer
    candidate_tools = select_tools(enhanced_query, all_tools, INITIAL_TOP_K)
    if not candidate_tools:
        LogResult("Pre-selection missed, using all tools (fallback)", also_print=True)
        candidate_tools = all_tools[:]
    else:
        for t in candidate_tools:
            LogResult(f"    - {t.name}", also_print=True)
    LogResult(f"Candidate pool size: {len(candidate_tools)}", also_print=True)
    return candidate_tools, BuildDeepseekTools(candidate_tools)


# ---------- Execution loop (modified: main model limited, INTERNAL_ROUTER uses full set) ----------
async def ExecutionLoop(
    session, messages, user_query, all_tools,
    round_count, execution_system, api_key,
    max_rounds=MAX_ROUNDS_PER_QUERY[0],
    packages_agent=None,  # only for main model filtering; INTERNAL_ROUTER does not apply
):
    """
    Modifications:
    - Main model uses all_tools (already filtered externally)
    - INTERNAL_ROUTER refreshes using the raw full list from the gateway (not limited by packages_agent)
    - Router applies blacklist, whitelist, pre-selection (Top-K), and yellowlist (soft avoid) in order.
    """
    LogResult("\n--- Entering execution loop (with built-in router, main model limited, router full) ---", also_print=True)
    url = "https://api.deepseek.com/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    if not messages or messages[0].get("role") != "system":
        messages.insert(0, {"role": "system", "content": execution_system})

    # Main model tool list (using filtered all_tools)
    deepseek_tools = BuildDeepseekTools(all_tools)
    deepseek_tools.append(progressive_disclosure)

    # ---------- Helper: filter tools by a pattern list (substring match) ----------
    def filter_tools_by_patterns(tools, patterns):
        """Return tools whose names contain any pattern in the list. If patterns is empty, returns all tools."""
        if not patterns:
            return tools
        matched = []
        for t in tools:
            for p in patterns:
                if p in t.name:
                    matched.append(t)
                    break
        return matched

    # ---------- Core router coroutine ----------
    async def internal_router_impl(model_input: str) -> str:
        """
        Sub-model processing logic: receives the task forwarded by the main model,
        queries matching tools, calls one once, and returns the result.
        When refreshing the tool list here, **does not apply packages_agent filtering**,
        directly uses the raw tool list returned by the gateway.
        """
        # 1. Build compressed context
        context = build_compressed_context(messages)

        # 2. Fetch candidate tools (force refresh, no packages_agent filtering)
        fresh_tools = all_tools  # fallback
        try:
            new_tools_result = await session.list_tools()
            if new_tools_result.tools:
                fresh_tools = new_tools_result.tools
                LogResult(f"[Router] Tool list refreshed (full set), now {len(fresh_tools)} tools available", also_print=True)
        except Exception as e:
            LogResult(f"[Router] Failed to refresh tool list: {e}, using fallback", also_print=True)

        # 3. Apply Blacklist (hard block)
        if ROUTER_BLACKLIST:
            before = len(fresh_tools)
            fresh_tools = [t for t in fresh_tools if not any(p in t.name for p in ROUTER_BLACKLIST)]
            LogResult(f"[Router] Blacklist removed {before - len(fresh_tools)} tools", also_print=True)

        # 4. Apply Whitelist (hard allow) - if non-empty, only keep matching tools
        if ROUTER_WHITELIST:
            before = len(fresh_tools)
            fresh_tools = filter_tools_by_patterns(fresh_tools, ROUTER_WHITELIST)
            LogResult(f"[Router] Whitelist kept {len(fresh_tools)} out of {before} tools", also_print=True)
            if not fresh_tools:
                return json.dumps({"status": "error", "message": "No tools match the whitelist for this request."})

        # 5. Pre-selection (relevance ranking and Top-K)
        candidate_tools, _ = DoToolPreSelection(
            user_query,
            model_input,
            fresh_tools
        )

        if not candidate_tools:
            return json.dumps({"status": "error", "message": "No suitable sub-tool found after pre-selection."})

        # 6. Apply Yellowlist (soft avoid)
        #    Combine main model's tools (all_tools) with user-defined ROUTER_YELLOWLIST.
        #    Use a set to avoid duplicates.
        yellow_patterns = set()
        # Add main model tool names (all_tools)
        for t in all_tools:
            yellow_patterns.add(t.name)
        # Add user-defined patterns
        for p in ROUTER_YELLOWLIST:
            yellow_patterns.add(p)

        if yellow_patterns:
            # Try to exclude yellowlisted tools from candidate_tools (which are already sorted by relevance)
            filtered_candidates = [t for t in candidate_tools if not any(p in t.name for p in yellow_patterns)]
            if filtered_candidates:
                # Use the filtered list (still sorted by relevance)
                candidate_tools = filtered_candidates
                LogResult(f"[Router] Yellowlist removed {len(candidate_tools) - len(filtered_candidates)} tools, {len(filtered_candidates)} remain", also_print=True)
            else:
                # All top-K tools are in yellowlist -> fallback to the most relevant one (top1)
                LogResult("[Router] Yellowlist removed all candidates, fallback to top1", also_print=True)
                candidate_tools = candidate_tools[:1]   # keep only the first (most relevant)

        # 7. Build System Prompt for sub-model
        sub_system = (
            "You are a fast tool caller. Your primary responsibility is to select the most appropriate tool from the given list and call it to fulfill the user's request.\n"
            "[Important Rules]\n"
            "1. You should call a tool whenever possible, as that is your core function. Call only ONE tool per request.\n"
            "2. If none of the available tools can reasonably fulfill the request, clearly explain why and suggest alternatives, rather than forcing a call.\n"
            "3. After calling a tool, return the result directly. Do not explain your reasoning or the process.\n"
            "4. If the tool returns an error, return the error message as-is without modification.\n"
            "5. Do not fabricate data or make assumptions beyond what the tools provide."
        )

        sub_messages = [
            {"role": "system", "content": sub_system},
            {"role": "user", "content": f"[History Summary]\n{context}\n\n[Current Task]\n{model_input}"}
        ]

        sub_payload = {
            "model": "deepseek-v4-flash",
            "messages": sub_messages,
            "tools": BuildDeepseekTools(candidate_tools),
            "tool_choice": "auto",
            "reasoning_effort": "max",              # 深度推理
            "max_tokens": 2000,
        }

        try:
            sub_response = post_with_retry(url, headers, sub_payload, max_retries=2, timeout=30)
            sub_data = sub_response.json()
        except Exception as e:
            return json.dumps({"status": "error", "message": f"Sub-model request failed: {str(e)}"})

        sub_choice = sub_data["choices"][0]["message"]

        if sub_choice.get("tool_calls"):
            first_call = sub_choice["tool_calls"][0]
            tool_name = first_call["function"]["name"]
            try:
                args = json.loads(first_call["function"]["arguments"])
            except json.JSONDecodeError:
                args = {}

            LogResult(f"    [Router] Sub-model decided to call tool: {tool_name}, args: {args}", also_print=True)
            tracker.record_router_call(intent=args.get("intent_summary", model_input)[:200], round_num=round_count)

            try:
                result = await session.call_tool(name=tool_name, arguments=args)
                tool_text = ""
                for item in result.content:
                    if item.type == "text":
                        tool_text += item.text
                if not tool_text:
                    tool_text = "Tool executed successfully but returned no text content"
                try:
                    json.loads(tool_text)
                    return tool_text
                except:
                    return json.dumps({"status": "success", "result": tool_text})
            except Exception as e:
                return json.dumps({"status": "error", "message": f"Tool execution failed: {str(e)}"})
        else:
            fallback_text = sub_choice.get("content", "Sub-model did not call a tool, please retry")
            return json.dumps({"status": "error", "message": fallback_text})

    # ---------- Main execution loop ----------
    error_round_bump = 5  # The additional rounds added when the tool makes the first round of errors
    
    while round_count <= max_rounds:
        round_count += 1
        LogResult(f"\n--- Round {round_count} (execution round) ---", also_print=True)

        payload = {
            "model": "deepseek-v4-flash",
            "messages": messages,
            "tools": deepseek_tools,
            "reasoning_effort": "max",              # 深度推理
            "tool_choice": "auto"
        }

        try:
            response = post_with_retry(url, headers, payload, max_retries=3, timeout=60)
            LogResult(f"Execution API status: {response.status_code}", also_print=True)
            response_data = response.json()
            # Record tokens per round
            if "usage" in response_data:
                tracker.record_token_usage(
                    total_tokens=response_data["usage"].get("total_tokens", 0),
                    prompt_tokens=response_data["usage"].get("prompt_tokens", 0),
                    completion_tokens=response_data["usage"].get("completion_tokens", 0),
                )
        except Exception as e:
            error_msg = f"API request failed (after retries): {str(e)}"
            LogResult(f"API error response: {error_msg}", also_print=True)
            tracker.record_execution_complete(None, round_count)
            tracker.record_cache_check(query_hash=user_query[:32], hit=False, parallel=True)
            return extract_final_answer(messages) or "API request failed", None

        if "choices" not in response_data or not response_data["choices"]:
            tracker.record_execution_complete(None, round_count)
            tracker.record_cache_check(query_hash=user_query[:32], hit=False, parallel=True)
            return "Response format error", None

        assistant_msg = response_data["choices"][0]["message"]
        messages.append(assistant_msg)
        content = assistant_msg.get("content", "")

        status_display = format_status_display(content)
        LogResult(f"Execution round status marker: {status_display}", also_print=True)
        display_text = content[-1200:] if len(content) > 1200 else content
        LogResult(f"Execution round reply (last 1200 chars): {display_text}", also_print=True)

        status = CheckTerminate(content)

        if status == "DIRECT_ANSWER":
            LogStateChange("ExecutionLoop", "DIRECT_ANSWER", f"round {round_count}")
            tracker.record_execution_complete("DIRECT_ANSWER", round_count)
            # Tools may have been called; record as parallel cache hit if answered with tool help
            tracker.record_cache_check(query_hash=user_query[:32], hit=True, parallel=True)
            return content, "DIRECT_ANSWER"

        if assistant_msg.get("tool_calls"):
            LogResult(">>> DeepSeek decided to call tools, starting concurrent execution...", also_print=True)

            router_tasks = []
            mcp_tasks = []
            router_count = 0

            for tc in assistant_msg["tool_calls"]:
                func_name = tc["function"]["name"]
                try:
                    arguments = json.loads(tc["function"]["arguments"])
                except json.JSONDecodeError:
                    arguments = {}

                LogResult(f"    Main model decided to call tool: {func_name}, args: {arguments}", also_print=True)

                if func_name == "INTERNAL_ROUTER":
                    router_count += 1
                    if router_count > MAX_INTERNAL_ROUTER_PER_ROUND:
                        error_msg = json.dumps({
                            "status": "error",
                            "message": f"Single-round INTERNAL_ROUTER calls exceeded limit ({MAX_INTERNAL_ROUTER_PER_ROUND}), please consolidate your needs and retry."
                        })
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc.get("id", ""),
                            "content": error_msg
                        })
                        LogResult(f"    (Single-round INTERNAL_ROUTER call limit exceeded, ignored)", also_print=True)
                        continue
                    router_tasks.append((tc, internal_router_impl(arguments.get("intent_summary", ""))))
                else:
                    mcp_tasks.append((tc, session.call_tool(name=func_name, arguments=arguments)))

            if mcp_tasks:
                # Collect coroutines to run concurrently
                mcp_coros = [coro for _, coro in mcp_tasks]
                mcp_results = await asyncio.gather(*mcp_coros, return_exceptions=True)

                for (tc, _), result in zip(mcp_tasks, mcp_results):
                    func_name = tc["function"]["name"]
                    if isinstance(result, Exception):
                        error_msg = f"Tool call failed: {str(result)}"
                        LogResult(f"    XXX {error_msg}", also_print=True)
                        tracker.record_tool_call(tool_name=func_name, success=False, duration_ms=0)
                        tracker.record_fallback(reason=f"tool_call_failed:{func_name}")
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc.get("id", ""),
                            "content": json.dumps({"status": "error", "message": error_msg})
                        })
                        if error_round_bump > 0: #Round penalty (once only)
                            round_count += error_round_bump
                            LogResult(f"    Bumped round count by {error_round_bump} to {round_count}", also_print=True)
                            error_round_bump = 0
                    else:
                        tool_text = ""
                        for item in result.content:
                            if item.type == "text":
                                tool_text = item.text
                                break
                        # Also detect tool errors embedded in the returned text
                        is_tool_error = False
                        if tool_text.strip().startswith("{"):
                            try:
                                parsed = json.loads(tool_text)
                                if isinstance(parsed, dict) and parsed.get("status") == "error":
                                    is_tool_error = True
                            except (json.JSONDecodeError, Exception):
                                pass
                        if not is_tool_error:
                            # Check common error patterns in tool output
                            error_patterns = ["permission denied", "not found", "cannot access",
                                              "no such file", "does not exist", "access denied",
                                              "failed to", "unable to", "error:", "exception:"]
                            text_lower = tool_text[:300].lower()
                            if any(p in text_lower for p in error_patterns):
                                is_tool_error = True
                        if is_tool_error:
                            tracker.record_tool_call(tool_name=func_name, success=False, duration_ms=0)
                            tracker.record_fallback(reason=f"tool_returned_error:{func_name}")
                            LogResult(f"    XXX Tool returned error: {tool_text[:300]}", also_print=True)
                            if error_round_bump > 0: #Round penalty (once only)
                                round_count += error_round_bump
                                LogResult(f"    Bumped round count by {error_round_bump} to {round_count}", also_print=True) 
                                error_round_bump = 0                          
                        else:
                            tracker.record_tool_call(tool_name=func_name, success=True, duration_ms=0)
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc.get("id", ""),
                            "content": tool_text
                        })
                        preview = tool_text[:500] + ("..." if len(tool_text) > 500 else "")
                        if not is_tool_error:
                            LogResult(f"    Tool returned successfully (total length {len(tool_text)} chars): {preview}", also_print=True)

            for tc, router_coro in router_tasks:
                result_text = await router_coro
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.get("id", ""),
                    "content": result_text
                })
                LogResult(f"    Router returned (total length {len(result_text)} chars)", also_print=True)

        else:
            LogStateChange("ExecutionLoop", "NO_STATUS", "No tool calls and no status marker, considered complete.")
            tracker.record_execution_complete("DIRECT_ANSWER", round_count)
            # No tool calls needed -> serial cache hit (answer from model knowledge)
            tracker.record_cache_check(query_hash=user_query[:32], hit=True, parallel=False)
            return content, "DIRECT_ANSWER"

    LogResult(f"\n Maximum conversation rounds ({max_rounds}) reached, terminating forcibly.", also_print=True)
    tracker.record_execution_complete("MAX_ROUNDS", round_count)
    tracker.record_cache_check(query_hash=user_query[:32], hit=False, parallel=True)
    return extract_final_answer(messages) or "Maximum rounds reached, no final answer obtained", None


# ---------- Deep thinking ----------
async def deep_think(messages, all_tools, api_key):
    """Deep thinking: call the model to re-plan and append the thinking result to messages."""
    LogResult("\n--- Deep thinking (re-planning) ---", also_print=True)
    url = "https://api.deepseek.com/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    # BUG FIX: If messages end with an assistant message containing tool_calls,
    # the API requires corresponding tool responses before any new user message.
    # Fix by inserting placeholder tool error responses to satisfy API message ordering.
    
    # temp_messages = messages.copy()
    _ensure_no_orphan_tool_calls(messages)

    hard_think_prompt = (
        "You are now in 'thinking mode'. You have seen the user's question and previous responses, and now you need to engage in deep thinking.\n"
        "Please re-examine the user's question, analyze previous attempts, propose a clearer problem-solving plan, and output your new plan step by step.")
    # temp_messages.append({"role": "user", "content": hard_think_prompt})
    messages.append({"role": "user", "content": hard_think_prompt})
    
    deepseek_tools = BuildDeepseekTools(all_tools)
    deepseek_tools.append(progressive_disclosure)

    payload = {
        "model": "deepseek-v4-flash",
        # "messages": temp_messages,
        "messages": messages,
        "tools": deepseek_tools,
        "reasoning_effort": "max",              # 深度推理
        "tool_choice": "none"
    }

    try:
        response = post_with_retry(url, headers, payload, max_retries=3, timeout=60)
        data = response.json()
        # Record tokens
        if "usage" in data:
            tracker.record_token_usage(
                total_tokens=data["usage"].get("total_tokens", 0),
                prompt_tokens=data["usage"].get("prompt_tokens", 0),
                completion_tokens=data["usage"].get("completion_tokens", 0),
            )
        think_text = data["choices"][0]["message"]["content"] or ""
        messages.append({"role": "assistant", "content": think_text})
        messages.append({"role": "user", "content": "Now call tools one by one according to the reasoning above and provide a detailed report."})
        LogResult(f"Deep thinking completed (last 1200 chars): {think_text[-1200:]}", also_print=True)
        return think_text
    except Exception as e:
        LogResult(f"Deep thinking failed: {e}", also_print=True)
        return None

# ---------- Final generation ----------
async def generate_fallback_answer(messages, all_tools, api_key):
    LogResult("\n--- Generating final answer ---", also_print=True)
    url = "https://api.deepseek.com/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    # BUG FIX: same orphan tool_calls fix as deep_think
    
    # temp_messages = messages.copy()
    _ensure_no_orphan_tool_calls(messages)

    fallback_instruction = (
        "\n\nFor the previous question, you could not obtain further information. Based on the data already available in the conversation, follow your reasoning process and produce a summary that is as helpful as possible in the form of a detailed report."
        "If information is insufficient, explicitly state which parts could not be determined."
    )
    # temp_messages.append({"role": "user", "content": fallback_instruction})
    messages.append({"role": "user", "content": fallback_instruction})

    deepseek_tools = BuildDeepseekTools(all_tools)
    deepseek_tools.append(progressive_disclosure)

    payload = {
        "model": "deepseek-v4-flash",
        "messages": messages,
        # "messages": temp_messages,
        "tools": deepseek_tools,
        "reasoning_effort": "max",              # 深度推理
        "tool_choice": "none"
    }

    try:
        response = post_with_retry(url, headers, payload, max_retries=3, timeout=60)
        data = response.json()
        # Record tokens
        if "usage" in data:
            tracker.record_token_usage(
                total_tokens=data["usage"].get("total_tokens", 0),
                prompt_tokens=data["usage"].get("prompt_tokens", 0),
                completion_tokens=data["usage"].get("completion_tokens", 0),
            )
        reply = data["choices"][0]["message"]["content"] or "No content"
        LogResult(f"Final reply (last 1200 chars): {reply[-1200:]}", also_print=True)
        return reply
    except Exception as e:
        return f"Fallback exception: {e}"
