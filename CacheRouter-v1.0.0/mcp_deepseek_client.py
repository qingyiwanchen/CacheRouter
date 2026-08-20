#!/usr/bin/env python3
"""
Main client: multi-turn dialogue, supports on-demand MCP gateway startup (keeps connection alive after start)
Supports --packages to control which skill packages the gateway loads, --packages-agent to control which skill packages the main model can call
Supports --session-id for persistent recovery of historical sessions
"""
import time
import asyncio
import sys
import argparse
from pathlib import Path
from datetime import datetime
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from common_functions import (
    SafePrint, LogResult, clean_answer,
    get_city_time,
    init_db, save_session, load_session, clean_surrogate,
)
from LLM_functions import (
    first_round_inference,
    DoToolPreSelection,
    ExecutionLoop,
    generate_fallback_answer,
    GLOBAL_SYSTEM_PROMPT,
    deepseek_apikey,
    MAX_ROUNDS_PER_QUERY,
    extra_instruction,
    deep_think,
)

# ── Experiment tracker import ──
_TRACKER_SCRIPTS = Path(__file__).resolve().parent / "skills" / "base" / "experiment-metrics" / "scripts"
if str(_TRACKER_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_TRACKER_SCRIPTS))
from _tracker_core import tracker

ENDURANCE_TIME_PER_LOOP = 60  # Maximum tolerable time per loop, in seconds

SKILLS_ROOT = "skills"


# ---------- Define two System Prompts (fixed) ----------
FIRST_ROUND_SYSTEM = GLOBAL_SYSTEM_PROMPT + extra_instruction
EXECUTION_SYSTEM = GLOBAL_SYSTEM_PROMPT

def should_trigger_deep_think(status: str, elapsed: float, full_history: list) -> bool:
    """
    Current thresholds (tunable):
    - Timeout: 60 seconds (ENDURANCE_TIME_PER_LOOP)
    - Tool call count: >= 4 calls in the current turn

    Triggers if ANY of the following conditions is true:
    1. The execution status is NOT "DIRECT_ANSWER" (e.g., max rounds reached or ambiguous).
    2. The elapsed time exceeds ENDURANCE_TIME_PER_LOOP (indicates heavy computation).
    3. The number of tool calls in this round is >= 4 (fragmented exploration).

    Returns:
        True if deep thinking should be triggered, False otherwise.
    """
    # Condition 1: status not successful
    if status != "DIRECT_ANSWER":
        return True

    # Condition 2: timeout
    if elapsed > ENDURANCE_TIME_PER_LOOP:
        return True

    # Condition 3: too many tool calls in the latest turn
    # Count tool messages that appear after the last user message
    tool_call_count = 0
    for msg in reversed(full_history):
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            tool_call_count += 1
        elif msg.get("role") == "user":
            break # Stop at the current turn's user message, ignoring previous turns
    if tool_call_count >= 4:
        return True

    return False

# ---------- Handle a single query (no gateway) ----------
async def first_round_only(compressed_history, full_history, user_query):
    compressed_history.append({"role": "user", "content": user_query})
    full_history.append({"role": "user", "content": user_query})

    first_result = await first_round_inference(compressed_history)
    if first_result["status"] == "error":
        return {"status": "error", "message": first_result.get("message")}

    first_answer = first_result["first_answer"]
    full_history.append({"role": "assistant", "content": first_answer})

    if first_result["status"] == "direct_answer":
        final_clean = clean_answer(first_answer)
        compressed_history.append({"role": "assistant", "content": final_clean})
        # full_history.append({"role": "assistant", "content": final_clean})
        # Serial cache hit: answered directly from model knowledge, no tools needed
        tracker.record_cache_check(query_hash=user_query[:32], hit=True, parallel=False)
        return {"status": "complete", "answer": final_clean}
    else:
        # Serial cache miss: needs tool execution
        tracker.record_cache_check(query_hash=user_query[:32], hit=False, parallel=False)
        full_history.append({"role": "user", "content": "Now call tools according to the reasoning outline above and provide answers."})
        # full_history.append({"role": "user", "content": "Now call tools one by one according to the reasoning outline above and provide detailed answers."})
        return {"status": "need_tool", "first_answer": first_answer, "user_query": user_query}


# ---------- Continue with tool execution (gateway must already be started) ----------
async def continue_with_tools(compressed_history, full_history, user_query, first_answer, session, all_tools, packages_agent=None):
    # ---- First attempt ----
    start_time = time.time()
    round_count = 1

    LogResult("First round answer: " + first_answer)

    answer, status = await ExecutionLoop(
        session, full_history, user_query, all_tools,
        round_count, EXECUTION_SYSTEM, deepseek_apikey,
        max_rounds=MAX_ROUNDS_PER_QUERY[0],
        packages_agent=packages_agent,
    )
    elapsed_first = time.time() - start_time

    LogResult(f"Second round answer: {answer}, elapsed: {elapsed_first:.2f}s", also_print=True)

    # Check if deep thinking is needed
    if not should_trigger_deep_think(status, elapsed_first, full_history):
        final_clean = clean_answer(answer)
        first_thought = clean_answer(first_answer)
        combined_reply = f"{first_thought}\n\n---\n\nBased on the above analysis and data, the final conclusion is as follows:\n{final_clean}"
        compressed_history.append({"role": "assistant", "content": combined_reply})
        # full_history.append({"role": "assistant", "content": final_clean})
        return {"status": "complete", "answer": final_clean}

    # ---- Deep thinking ----
    LogResult("First attempt did not meet expectations (timeout, too many tool calls, or abnormal status), triggering deep thinking", also_print=True)
    tracker.record_deep_think(True, reason=f"elapsed={elapsed_first:.1f}s")
    think_result = await deep_think(full_history, all_tools, deepseek_apikey)
    if think_result is None:
        LogResult("Deep thinking failed, directly generating fallback answer", also_print=True)
        tracker.record_fallback(reason="deep_think_failed")
        fallback = await generate_fallback_answer(full_history, all_tools, deepseek_apikey)
        fallback_clean = clean_answer(fallback)
        compressed_history.append({"role": "assistant", "content": fallback_clean})
        full_history.append({"role": "assistant", "content": fallback_clean})
        return {"status": "complete", "answer": fallback_clean}

    # ---- Second attempt ----
    second_start = time.time()
    round_count = 1

    answer, status = await ExecutionLoop(
        session, full_history, user_query, all_tools,
        round_count, EXECUTION_SYSTEM, deepseek_apikey,
        max_rounds=MAX_ROUNDS_PER_QUERY[1],
        packages_agent=packages_agent,
    )
    elapsed_second = time.time() - second_start

    if status == "DIRECT_ANSWER":
        final_clean = clean_answer(answer)
        compressed_history.append({"role": "assistant", "content": final_clean})
        # full_history.append({"role": "assistant", "content": final_clean})
        return {"status": "complete", "answer": final_clean}
    else:
        LogResult(f"Second attempt failed (status: {status}, elapsed: {elapsed_second:.2f}s), falling back", also_print=True)
        tracker.record_fallback(reason="second_attempt_failed")
        fallback = await generate_fallback_answer(full_history, all_tools, deepseek_apikey)
        fallback_clean = clean_answer(fallback)
        first_thought = clean_answer(first_answer)
        combined_reply = f"{first_thought}\n\n---\n\nBased on the above analysis and data, the final conclusion is as follows:\n{fallback_clean}"
        compressed_history.append({"role": "assistant", "content": combined_reply})
        full_history.append({"role": "assistant", "content": fallback_clean})
        return {"status": "complete", "answer": fallback_clean}


# ---------- Gateway mode ----------
async def run_gateway_mode(compressed_history, full_history, current_user_query, current_first_answer,
                           gateway_args, max_conversations, conversation_count, session_id, packages_agent=None):
    SafePrint("Tools needed, starting MCP gateway (all subsequent questions will reuse this gateway)...")
    server_params = StdioServerParameters(command="python", args=gateway_args)
    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            tools_result = await session.list_tools()
            all_tools_original = tools_result.tools

            # ---------- Filter tools based on packages_agent ----------
            if packages_agent is None:
                all_tools = all_tools_original
                SafePrint(f"Main model is not restricted by packages, {len(all_tools)} tools available")
            else:
                allowed_set = set(packages_agent) if packages_agent else set()
                if not allowed_set:
                    all_tools = []
                    SafePrint("Main model is not allowed to use any tools (PACKAGES_AGENT is empty list)")
                else:
                    all_tools = [t for t in all_tools_original if t.name.split("__")[0] in allowed_set]
                    SafePrint(f"Main model is only allowed to use packages: {', '.join(allowed_set)}, after filtering: {len(all_tools)} tools")

            SafePrint(f"Gateway loaded {len(all_tools_original)} tools in total (including package prefixes)")

            # Process the current question that triggered the gateway
            final_result = await continue_with_tools(
                compressed_history, full_history,
                current_user_query, current_first_answer,
                session, all_tools,
                packages_agent=packages_agent
            )
            if final_result["status"] == "complete":
                conversation_count += 1
                tracker.end_query(cache_hit=False)
                SafePrint(f"\nAssistant: {final_result['answer']}")
                save_session(session_id, full_history, compressed_history)
            else:
                SafePrint(f"\nError: {final_result.get('message')}")

            # Enter the gateway-mode main loop, continue processing subsequent user input
            print("\n===== Gateway started, all subsequent questions will use tools =====")
            while True:
                try:
                    user_input = input("\nYou: ").strip()
                    if not user_input:
                        print("Please enter valid content, cannot be empty.")
                        continue
                    user_input = clean_surrogate(user_input)
                except (KeyboardInterrupt, EOFError):
                    print("\nExiting conversation.")
                    return conversation_count

                if user_input.lower() in ("exit", "quit", '\\', '、'):
                    print("Goodbye!")
                    return conversation_count

                if conversation_count >= max_conversations:
                    SafePrint(f"Maximum conversation rounds ({max_conversations}) reached, no more questions accepted.")
                    return conversation_count

                # In gateway mode, directly run the full flow (including first round and tools)
                tracker.begin_query(user_input)
                first_result = await first_round_only(compressed_history, full_history, user_input)
                if first_result["status"] == "error":
                    SafePrint(f"\nError: {first_result.get('message')}")
                    continue
                if first_result["status"] == "complete":
                    conversation_count += 1
                    tracker.end_query(cache_hit=True)
                    SafePrint(f"\nAssistant: {first_result['answer']}")
                    save_session(session_id, full_history, compressed_history)
                    continue
                # need_tool
                if first_result["status"] == "need_tool":
                    final_result = await continue_with_tools(
                        compressed_history, full_history,
                        first_result["user_query"], first_result["first_answer"],
                        session, all_tools,
                        packages_agent=packages_agent
                    )
                    if final_result["status"] == "complete":
                        conversation_count += 1
                        tracker.end_query(cache_hit=False)
                        SafePrint(f"\nAssistant: {final_result['answer']}")
                        save_session(session_id, full_history, compressed_history)
                    else:
                        SafePrint(f"\nError: {final_result.get('message')}")


# ---------- Main function ----------
async def main():
    if deepseek_apikey is None:
        SafePrint("Error: Missing DeepSeek API Key")
        return

    parser = argparse.ArgumentParser()
    parser.add_argument("--packages", type=str, default=None, help="Specify skill packages for gateway to load (comma-separated)")
    parser.add_argument("--packages-agent", type=str, default=None, help="Skill packages available to the main model (comma-separated), if not specified all are available")
    parser.add_argument("--max-rounds", type=int, default=0, help="Maximum conversation rounds (0 means unlimited)")
    parser.add_argument("--initial-query", type=str, default="", help="Preset initial question")
    parser.add_argument("--session-id", type=str, default=None, help="Restore historical session ID, if not specified automatically generates a new ID")
    args = parser.parse_args()

    init_db()

    max_conversations = args.max_rounds if args.max_rounds > 0 else float('inf')
    initial_query = args.initial_query.strip()
    if initial_query:
        initial_query = clean_surrogate(initial_query)

    # Parse packages_agent
    if args.packages_agent is None:
        packages_agent = None
    else:
        if args.packages_agent.strip() == "":
            packages_agent = []
        else:
            packages_agent = [p.strip() for p in args.packages_agent.split(",") if p.strip()]

    # Build gateway startup arguments
    gateway_args = [str(Path(__file__).resolve().parent / "gateway_server.py"), "--skills-root", SKILLS_ROOT]
    if args.packages is not None:
        if args.packages.strip() == "":
            gateway_args.extend(["--packages", ""])
        else:
            gateway_args.extend(["--packages", args.packages])
        SafePrint(f"[INFO] Gateway will only load packages: {args.packages}")
    else:
        SafePrint("[INFO] Gateway will load all skill packages")

    # ---------- Initialize both histories (supports loading existing sessions) ----------
    if args.session_id:
        session_id = args.session_id
        full_hist, comp_hist = load_session(session_id)
        if full_hist and comp_hist:
            full_history = full_hist
            compressed_history = comp_hist
            SafePrint(f"[INFO] Restored session: {session_id}, {len(full_history)} messages")
        else:
            SafePrint(f"[WARN] Session {session_id} does not exist, creating new session")
            full_history = [{"role": "system", "content": EXECUTION_SYSTEM}]
            compressed_history = [{"role": "system", "content": FIRST_ROUND_SYSTEM}]
    else:
        session_id = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        full_history = [{"role": "system", "content": EXECUTION_SYSTEM}]
        compressed_history = [{"role": "system", "content": FIRST_ROUND_SYSTEM}]
        SafePrint(f"[INFO] New session: {session_id}")

    # Sync tracker session_id with conversation session_id (for log filename alignment)
    tracker.set_session_id(session_id)

    conversation_count = 0

    # Process preset question
    if initial_query:
        SafePrint(f"\n[Preset question] {initial_query}")
        tracker.begin_query(initial_query)
        result = await first_round_only(compressed_history, full_history, initial_query)
        if result["status"] == "error":
            SafePrint(f"\nError: {result.get('message')}")
        elif result["status"] == "complete":
            conversation_count += 1
            tracker.end_query(cache_hit=True)
            SafePrint(f"\nAssistant: {result['answer']}")
            save_session(session_id, full_history, compressed_history)
        elif result["status"] == "need_tool":
            _ = await run_gateway_mode(
                compressed_history, full_history,
                result["user_query"], result["first_answer"],
                gateway_args, max_conversations, conversation_count,
                session_id,
                packages_agent=packages_agent
            )
            return

    # Interactive main loop (pre-gateway phase)
    print("\n===== Multi-turn dialogue mode started (no-tool phase) - enter 'exit' or 'quit' or '\\' or '、' to exit =====")
    while True:
        try:
            user_input = input("\nYou: ").strip()
            if not user_input:
                print("Please enter valid content, cannot be empty.")
                continue
            user_input = clean_surrogate(user_input)
        except (KeyboardInterrupt, EOFError):
            print("\nExiting conversation.")
            break

        if user_input.lower() in ("exit", "quit", '\\', '、'):
            print("Goodbye!")
            break

        if conversation_count >= max_conversations:
            SafePrint(f"Maximum conversation rounds ({args.max_rounds}) reached, no more questions accepted.")
            break

        tracker.begin_query(user_input)
        result = await first_round_only(compressed_history, full_history, user_input)

        if result["status"] == "error":
            SafePrint(f"\nError: {result.get('message')}")
            continue

        if result["status"] == "complete":
            conversation_count += 1
            tracker.end_query(cache_hit=True)
            SafePrint(f"\nAssistant: {result['answer']}")
            save_session(session_id, full_history, compressed_history)
            continue

        if result["status"] == "need_tool":
            _ = await run_gateway_mode(
                compressed_history, full_history,
                result["user_query"], result["first_answer"],
                gateway_args, max_conversations, conversation_count,
                session_id,
                packages_agent=packages_agent
            )
            break


if __name__ == "__main__":
    asyncio.run(main())
