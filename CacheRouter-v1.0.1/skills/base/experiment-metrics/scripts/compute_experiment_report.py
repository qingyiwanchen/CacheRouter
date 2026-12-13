#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MCP tool: compute_experiment_report — full post-experiment analysis.

Supports TWO input formats:
  1. JSONL (default): raw event log, one JSON event per line
  2. Batch JSON: structured batch_results JSON with experiments/results/metrics_delta

Usage:
  python scripts/compute_experiment_report.py --log <path_to_log> [--format auto]
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


# ── helpers ─────────────────────────────────────────────────────────────

def _pct(n, d):
    """Safe percentage to 4 decimal places."""
    return round(n / d, 4) if d else 0.0


def _optional_pct(n, d):
    """Optional percentage: returns None when denominator is 0."""
    return round(n / d, 4) if d else None


def _correlate_cache_tokens(cache_events, token_events):
    """
    Compute token-weighted cache metrics by correlating cache_check events with
    token_usage events.

    Two sources are supported:
      1. New-style tracker: cache_check events carry a `cached_prompt_tokens` field
         (already correlated at record time) — used directly.
      2. Fallback: temporal correlation — each cache_check is matched with the
         nearest unconsumed token_usage event within +/-100 ms (token_usage is emitted
         a few ms before its cache_check).

    Returns (hit_prompt_tokens, miss_prompt_tokens, pairs).
    """
    hit_pt = 0
    miss_pt = 0
    pairs = 0
    consumed = set()  # indices of token_usage events already matched

    for cev in cache_events:
        # Source 1: embedded correlation from the tracker
        emb = cev.get("cached_prompt_tokens")
        if emb is not None and emb > 0:
            if cev.get("hit"):
                hit_pt += emb
            else:
                miss_pt += emb
            pairs += 1
            continue

        # Source 2: temporal fallback (older logs without embedded tokens)
        cts = cev.get("ts", 0)
        best = None  # (diff_ms, idx, token_event)
        for i, tev in enumerate(token_events):
            if i in consumed:
                continue
            diff_ms = abs(tev.get("ts", 0) - cts) * 1000
            if diff_ms < 100.0 and (best is None or diff_ms < best[0]):
                best = (diff_ms, i, tev)
        if best is not None:
            _, i, tev = best
            consumed.add(i)
            pt = tev.get("prompt_tokens", 0)
            if cev.get("hit"):
                hit_pt += pt
            else:
                miss_pt += pt
            pairs += 1

    return hit_pt, miss_pt, pairs


def _flatten_results(exp_data):
    """Yield all individual result items from an experiment, flattening grouped results."""
    raw = exp_data.get("results", [])
    if isinstance(raw, list):
        yield from raw
    elif isinstance(raw, dict):
        # grouped results like experiment_3 / experiment_7
        for group_items in raw.values():
            yield from group_items


# ── JSONL parser (original) ────────────────────────────────────────────

def _analyze_jsonl(log_path: Path) -> dict:
    """Parse a JSONL log file and compute all evaluation metrics."""
    events = Counter()
    first_rounds = []
    deep_think_events = []
    fallback_events = []
    router_events = []
    tool_events = []
    cache_events = []
    execution_events = []
    token_events = []

    with open(log_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            etype = ev.get("event")
            events[etype] += 1

            if etype == "first_round":
                first_rounds.append(ev)
            elif etype == "deep_think":
                deep_think_events.append(ev)
            elif etype == "fallback":
                fallback_events.append(ev)
            elif etype == "router_call":
                router_events.append(ev)
            elif etype == "tool_call":
                tool_events.append(ev)
            elif etype == "cache_check":
                cache_events.append(ev)
            elif etype == "execution_complete":
                execution_events.append(ev)
            elif etype == "token_usage":
                token_events.append(ev)

    total_queries = len(first_rounds)
    direct_answers = sum(1 for e in first_rounds if e.get("status") == "direct_answer")
    need_tools = sum(1 for e in first_rounds if e.get("status") == "need_tool")

    deep_think_triggered = sum(1 for e in deep_think_events if e.get("triggered"))
    dt_reasons = Counter(e.get("reason", "") for e in deep_think_events)

    fallback_reasons = Counter(e.get("reason", "") for e in fallback_events)

    tool_success = sum(1 for e in tool_events if e.get("success"))
    tool_fail = sum(1 for e in tool_events if not e.get("success"))
    tool_by_name = defaultdict(lambda: {"ok": 0, "fail": 0})
    for e in tool_events:
        name = e.get("tool", "unknown")
        if e.get("success"):
            tool_by_name[name]["ok"] += 1
        else:
            tool_by_name[name]["fail"] += 1

    cache_serial_hits = sum(1 for e in cache_events if e.get("hit") and not e.get("parallel"))
    cache_parallel_hits = sum(1 for e in cache_events if e.get("hit") and e.get("parallel"))
    cache_misses = sum(1 for e in cache_events if not e.get("hit"))
    cache_total_checks = len(cache_events)

    # Token-weighted cache metrics: correlate cache_check ↔ token_usage
    cache_hit_prompt_tokens, cache_miss_prompt_tokens, cache_token_pairs = _correlate_cache_tokens(
        cache_events, token_events
    )

    exec_direct = sum(1 for e in execution_events if e.get("status") == "DIRECT_ANSWER")
    exec_max = sum(1 for e in execution_events if e.get("status") == "MAX_ROUNDS")
    exec_other = sum(1 for e in execution_events if e.get("status") not in ("DIRECT_ANSWER", "MAX_ROUNDS"))
    total_rounds = sum(e.get("rounds", 0) for e in execution_events)
    exec_count = len(execution_events)

    total_prompt = sum(e.get("prompt_tokens", 0) for e in token_events)
    total_completion = sum(e.get("completion_tokens", 0) for e in token_events)
    total_tokens_all = sum(e.get("total_tokens", 0) for e in token_events)

    long_chains = [e for e in execution_events if e.get("is_long_chain")]
    long_chain_success = sum(1 for e in long_chains if e.get("status") == "DIRECT_ANSWER")

    return _build_report(
        log_path=log_path,
        total_events=sum(events.values()),
        event_breakdown=dict(events),
        total_queries=total_queries,
        direct_answers=direct_answers,
        need_tools=need_tools,
        deep_think_triggered=deep_think_triggered,
        dt_reasons=dt_reasons,
        fallback_count=len(fallback_events),
        fallback_reasons=fallback_reasons,
        router_count=len(router_events),
        tool_success=tool_success,
        tool_fail=tool_fail,
        tool_by_name=dict(tool_by_name),
        cache_serial_hits=cache_serial_hits,
        cache_parallel_hits=cache_parallel_hits,
        cache_misses=cache_misses,
        cache_total_checks=cache_total_checks,
        cache_hit_prompt_tokens=cache_hit_prompt_tokens,
        cache_miss_prompt_tokens=cache_miss_prompt_tokens,
        cache_token_pairs=cache_token_pairs,
        exec_count=exec_count,
        exec_direct=exec_direct,
        exec_max=exec_max,
        exec_other=exec_other,
        total_rounds=total_rounds,
        total_prompt=total_prompt,
        total_completion=total_completion,
        total_tokens_all=total_tokens_all,
        token_event_count=len(token_events),
        long_chain_success=long_chain_success,
        long_chain_total=len(long_chains),
        source_format="jsonl",
    )


# ── Batch JSON parser ──────────────────────────────────────────────────

def _analyze_batch_json(log_path: Path) -> dict:
    """Parse a batch_results JSON file and compute all evaluable metrics."""
    with open(log_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    experiments = {}  # ordered
    all_results = []
    md_total_tokens = 0
    md_total_elapsed = 0.0
    exp_count = 0

    for key, exp in data.items():
        if not isinstance(exp, dict) or "results" not in exp:
            continue
        exp_count += 1
        experiments[key] = exp
        items = list(_flatten_results(exp))
        all_results.extend(items)

        # Aggregate metrics_delta from the experiment-level summary
        md = exp.get("metrics_delta") or {}
        md_total_tokens += md.get("total_tokens", 0) if isinstance(md, dict) else 0
        md_total_elapsed += md.get("elapsed_sec", 0.0) if isinstance(md, dict) else 0

    total_queries = len(all_results)

    if total_queries == 0:
        return {
            "status": "error",
            "message": f"No result items found in batch JSON: {log_path}",
            "experiments_found": exp_count,
        }

    # Counters from individual result items
    direct_answers = sum(1 for r in all_results if r.get("status") == "direct_answer")
    need_tools = sum(1 for r in all_results if r.get("status") == "complete" or r.get("rounds", 0) > 0)
    deep_think_triggered = sum(1 for r in all_results if r.get("deep_think_triggered"))
    # Fallback: explicit field + inferred (deep_think triggered means first attempt failed)
    explicit_fallback = sum(1 for r in all_results if r.get("fallback_triggered"))
    inferred_fallback = sum(
        1 for r in all_results
        if r.get("deep_think_triggered") and not r.get("fallback_triggered")
    )
    fallback_count = explicit_fallback + inferred_fallback
    router_count = sum(r.get("router_calls", 0) for r in all_results)
    total_rounds = sum(r.get("rounds", 0) for r in all_results)
    total_elapsed = sum(r.get("elapsed", 0) for r in all_results) if not md_total_elapsed else md_total_elapsed
    error_count = sum(1 for r in all_results if r.get("error"))

    # ── Infer cache metrics from result items ──
    # Serial cache: status == "direct_answer" means answered from model knowledge (no tools)
    cache_serial_hits_batch = direct_answers
    # Parallel cache: status == "complete" but deep_think NOT triggered → tools succeeded first try
    cache_parallel_hits_batch = sum(
        1 for r in all_results
        if r.get("status") == "complete" and not r.get("deep_think_triggered")
    )
    # Cache misses: needed deep think
    cache_misses_batch = sum(
        1 for r in all_results if r.get("deep_think_triggered")
    )
    cache_total_checks_batch = cache_serial_hits_batch + cache_parallel_hits_batch + cache_misses_batch

    # ── Infer tool metrics from result items ──
    # Queries with router_calls > 0 had tool execution
    queries_with_tools = sum(1 for r in all_results if r.get("router_calls", 0) > 0)
    total_router_calls = router_count
    # Queries with router_calls == 0 but status == "complete" used tools via main model directly
    queries_with_main_model_tools = sum(
        1 for r in all_results
        if r.get("router_calls", 0) == 0 and r.get("status") == "complete" and r.get("rounds", 0) > 0
    )
    total_tool_queries = queries_with_tools + queries_with_main_model_tools
    # Estimate successful tool queries (no error during tool execution)
    tool_queries_success = total_tool_queries - sum(
        1 for r in all_results
        if r.get("error") and (r.get("router_calls", 0) > 0 or r.get("rounds", 0) > 0)
    )

    # ── Per-experiment breakdown ──
    per_exp = {}
    for key, exp in experiments.items():
        items = list(_flatten_results(exp))
        md = exp.get("metrics_delta") or {}
        exp_serial = sum(1 for r in items if r.get("status") == "direct_answer")
        exp_parallel = sum(1 for r in items if r.get("status") == "complete" and not r.get("deep_think_triggered"))
        per_exp[key] = {
            "name": exp.get("name", key),
            "queries": len(items),
            "tokens": md.get("total_tokens", 0) if isinstance(md, dict) else 0,
            "elapsed_sec": md.get("elapsed_sec", 0.0) if isinstance(md, dict) else 0,
            "status_counts": dict(Counter(r.get("status") for r in items)),
            "deep_think_count": sum(1 for r in items if r.get("deep_think_triggered")),
            "fallback_count": sum(1 for r in items if r.get("fallback_triggered")),
            "fallback_inferred": sum(1 for r in items if r.get("deep_think_triggered") and not r.get("fallback_triggered")),
            "cache": {
                "serial_hits": exp_serial,
                "parallel_hits": exp_parallel,
                "cache_misses": sum(1 for r in items if r.get("deep_think_triggered")),
            },
            "tool_usage": {
                "with_router": sum(1 for r in items if r.get("router_calls", 0) > 0),
                "main_model_direct": sum(1 for r in items if r.get("router_calls", 0) == 0 and r.get("status") == "complete" and r.get("rounds", 0) > 0),
                "total_router_calls": sum(r.get("router_calls", 0) for r in items),
            },
        }

    return _build_report(
        log_path=log_path,
        total_events=total_queries,
        event_breakdown={"batch_results_items": total_queries, "experiments": exp_count},
        total_queries=total_queries,
        direct_answers=direct_answers,
        need_tools=need_tools,
        deep_think_triggered=deep_think_triggered,
        dt_reasons=Counter(),
        fallback_count=fallback_count,
        fallback_reasons=Counter(),
        router_count=router_count,
        tool_success=tool_queries_success,
        tool_fail=total_tool_queries - tool_queries_success,
        tool_by_name={},
        cache_serial_hits=cache_serial_hits_batch,
        cache_parallel_hits=cache_parallel_hits_batch,
        cache_misses=cache_misses_batch,
        cache_total_checks=cache_total_checks_batch,
        # batch_results JSON carries no per-call token usage, so token-weighted
        # cache metrics are unavailable here (only query-level inference is possible)
        cache_hit_prompt_tokens=0,
        cache_miss_prompt_tokens=0,
        cache_token_pairs=0,
        exec_count=total_queries,
        exec_direct=direct_answers,
        exec_max=0,
        exec_other=total_queries - direct_answers,
        total_rounds=total_rounds,
        total_prompt=0,
        total_completion=0,
        total_tokens_all=md_total_tokens,
        token_event_count=exp_count,
        long_chain_success=0,
        long_chain_total=0,
        source_format="batch_json",
        extra_fields={
            "experiments": exp_count,
            "experiment_details": per_exp,
            "total_elapsed_sec": total_elapsed,
            "errors": error_count,
            "cache_inference_note": "Serial cache hit = direct_answer; parallel cache hit = complete no deep_think; cache miss = deep_think_triggered",
            "cache_token_note": "batch_results JSON does not contain per-call token_usage events; token-weighted cache metrics require the jsonl event log (see --format jsonl)",
            "tool_inference_note": "Tool queries = router_calls>0 OR (complete AND rounds>0); success = no error",
            "fallback_inference_note": "Fallback = explicit fallback_triggered OR (deep_think triggered without explicit fallback)",
        },
    )


# ── Report builder (shared) ────────────────────────────────────────────

def _build_report(*,
                  log_path, total_events, event_breakdown,
                  total_queries, direct_answers, need_tools,
                  deep_think_triggered, dt_reasons,
                  fallback_count, fallback_reasons,
                  router_count,
                  tool_success, tool_fail, tool_by_name,
                  cache_serial_hits, cache_parallel_hits, cache_misses, cache_total_checks,
                  cache_hit_prompt_tokens=0, cache_miss_prompt_tokens=0, cache_token_pairs=0,
                  exec_count, exec_direct, exec_max, exec_other,
                  total_rounds,
                  total_prompt, total_completion, total_tokens_all, token_event_count,
                  long_chain_success, long_chain_total,
                  source_format,
                  extra_fields=None):
    """Assemble the final report dict from pre-computed values."""

    report = {
        "report_type": "experiment_metrics",
        "source_format": source_format,
        "log_file": str(log_path),
        "total_events_parsed": total_events,
        "event_breakdown": event_breakdown,

        "1__serial_cache_hit_rate": {
            "description": "Serial task cache hit rate",
            "hits": cache_serial_hits,
            "total_checks": cache_total_checks,
            "note": "null = no cache layer active, add record_cache_check() calls to enable",
        },
        "2__parallel_cache_hit_rate": {
            "description": "Parallel task cache hit rate",
            "hits": cache_parallel_hits,
            "total_checks": cache_total_checks,
            "note": "null = no cache layer active, add record_cache_check() calls to enable",
        },
        "2b__cache_hit_token_ratio": {
            "description": "Cache hit token ratio (token-weighted): cache-hit prompt tokens / (hit+miss) prompt tokens",
            "cache_hit_prompt_tokens": cache_hit_prompt_tokens,
            "cache_miss_prompt_tokens": cache_miss_prompt_tokens,
            "correlated_pairs": cache_token_pairs,
            "note": "Correlates cache_check with token_usage events (embedded cached_prompt_tokens or +/-100ms temporal match); None = no correlation available (e.g. batch_results JSON without per-call usage)",
        },
        "3__long_chain_success_rate": {
            "description": "Long conversation chain (>5 rounds) success rate",
            "successful_chains": long_chain_success,
            "total_long_chains": long_chain_total,
            "note": "batch_results JSON does not track per-round count; set total=0",
        },
        "4__direct_answer_rate": {
            "description": "Simple question → direct answer rate (no deep_think needed)",
            "direct_answers": direct_answers,
            "total_queries": total_queries,
        },
        "5__deep_think_trigger_rate": {
            "description": "Complex question → deep_think trigger rate (among need_tool queries)",
            "deep_think_triggered": deep_think_triggered,
            "total_need_tool_queries": need_tools,
            "reason_breakdown": dict(dt_reasons),
        },
        "6__fallback_trigger_rate": {
            "description": "Unanswerable → fallback trigger rate",
            "fallback_triggered": fallback_count,
            "total_queries": total_queries,
            "reason_breakdown": dict(fallback_reasons),
        },
        "7__router_trigger_rate": {
            "description": "Tricky question → INTERNAL_ROUTER trigger rate",
            "router_calls": router_count,
            "total_need_tool_queries": need_tools,
        },
        "8__tool_call_success_rate": {
            "description": "Skill/tool call success rate",
            "successful": tool_success,
            "failed": tool_fail,
            "total": tool_success + tool_fail,
            "by_tool": tool_by_name,
        },
        "token_usage": {
            "description": "Token consumption across all API calls",
            "total_api_calls": token_event_count,
            "total_prompt_tokens": total_prompt,
            "total_completion_tokens": total_completion,
            "total_tokens": total_tokens_all,
            "cache_hit_prompt_tokens": cache_hit_prompt_tokens,
            "cache_miss_prompt_tokens": cache_miss_prompt_tokens,
            "cache_hit_token_ratio": _optional_pct(cache_hit_prompt_tokens, cache_hit_prompt_tokens + cache_miss_prompt_tokens),
            "cache_hit_token_ratio_in_total": _optional_pct(cache_hit_prompt_tokens, total_prompt),
            "avg_prompt_per_call": round(total_prompt / token_event_count, 1) if token_event_count else 0,
            "avg_completion_per_call": round(total_completion / token_event_count, 1) if token_event_count else 0,
            "avg_tokens_per_query": round(total_tokens_all / total_queries, 1) if total_queries else 0,
        },
        "supplementary": {
            "execution_complete": exec_count,
            "execution_direct_answer": exec_direct,
            "execution_max_rounds": exec_max,
            "execution_other": exec_other,
            "avg_rounds_per_execution": round(total_rounds / exec_count, 2) if exec_count else 0,
            "avg_executions_per_query": round(exec_count / total_queries, 2) if total_queries else 0,
        },
        "derived_metrics": {
            "cache_hit_rate_serial": _optional_pct(cache_serial_hits, cache_total_checks),
            "cache_hit_rate_parallel": _optional_pct(cache_parallel_hits, cache_total_checks),
            "cache_hit_rate_overall": _optional_pct(cache_serial_hits + cache_parallel_hits, cache_total_checks),
            "cache_hit_token_ratio": _optional_pct(cache_hit_prompt_tokens, cache_hit_prompt_tokens + cache_miss_prompt_tokens),
            "long_chain_success_rate": _pct(long_chain_success, long_chain_total),
            "direct_answer_rate": _pct(direct_answers, total_queries),
            "need_tool_rate": _pct(need_tools, total_queries),
            "deep_think_trigger_rate": _pct(deep_think_triggered, need_tools),
            "fallback_rate": _pct(fallback_count, total_queries),
            "router_calls_per_need_tool_query": round(router_count / need_tools, 4) if need_tools else 0.0,
            "tool_success_rate": _pct(tool_success, tool_success + tool_fail),
            "error_rate": _pct(
                sum(1 for k, v in report.get("supplementary", {}).items() if "error" in k),
                1
            ) if False else None,  # placeholder; overridden below if extra_fields has errors
        },
    }

    # Override error_rate if extra_fields provides it
    if extra_fields and "errors" in extra_fields:
        report["derived_metrics"]["error_rate"] = _pct(extra_fields["errors"], total_queries)

    if extra_fields:
        # Add batch-specific extra sections
        if "experiments" in extra_fields:
            report["experiment_summary"] = {
                "experiment_count": extra_fields["experiments"],
                "per_experiment": extra_fields.get("experiment_details", {}),
            }
        if "total_elapsed_sec" in extra_fields:
            report["total_elapsed_sec"] = extra_fields["total_elapsed_sec"]
        if "note" in extra_fields:
            report["batch_note"] = extra_fields["note"]
        if "cache_token_note" in extra_fields:
            report["cache_token_note"] = extra_fields["cache_token_note"]

    return report


# ── Format detection ────────────────────────────────────────────────────

def _detect_format(log_path: Path) -> str:
    """Auto-detect log format: 'jsonl' or 'batch'."""
    ext = log_path.suffix.lower()
    if ext == ".jsonl":
        return "jsonl"

    # Try reading first few non-empty lines
    with open(log_path, "r", encoding="utf-8") as f:
        first_line = ""
        for line in f:
            stripped = line.strip()
            if stripped:
                first_line = stripped
                break

    # JSONL: first line starts with { and has "event" key
    if first_line.startswith("{"):
        try:
            obj = json.loads(first_line)
            if "event" in obj:
                return "jsonl"
        except json.JSONDecodeError:
            pass

    # Batch JSON: starts with { and contains experiment_X or batch_timestamp
    if first_line.startswith("{"):
        try:
            # Read the whole file to determine structure
            pass
        except Exception:
            pass

    # Heuristic: look for "experiment_" or "metrics_delta" in content
    content_sample = ""
    with open(log_path, "r", encoding="utf-8") as f:
        content_sample = f.read(8192)
    if '"experiment_' in content_sample or '"batch_timestamp"' in content_sample:
        return "batch"

    return "jsonl"  # default fallback


# ── Main ────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Full post-experiment analysis from JSONL event log or batch_results JSON."
    )
    parser.add_argument(
        "--log", type=str, required=True,
        help="Path to the experiment log file (.jsonl or .json)"
    )
    parser.add_argument(
        "--format", type=str, default="auto",
        choices=["auto", "jsonl", "batch"],
        help="Log format: auto-detect (default), jsonl, or batch"
    )
    parser.add_argument(
        "--pretty", action="store_true", default=True,
        help="Pretty-print the output JSON (default: True)"
    )
    parser.add_argument(
        "--no-pretty", action="store_false", dest="pretty",
        help="Compact JSON output"
    )
    args = parser.parse_args()

    log_path = Path(args.log)

    if not log_path.is_file():
        print(json.dumps({"status": "error", "message": f"Log file not found: {log_path}"},
                         ensure_ascii=False))
        sys.exit(1)

    fmt = args.format
    if fmt == "auto":
        fmt = _detect_format(log_path)

    if fmt == "jsonl":
        report = _analyze_jsonl(log_path)
    elif fmt == "batch":
        report = _analyze_batch_json(log_path)
    else:
        print(json.dumps({"status": "error", "message": f"Unknown format: {fmt}"},
                         ensure_ascii=False))
        sys.exit(1)

    indent = 2 if args.pretty else None
    print(json.dumps(report, ensure_ascii=False, indent=indent))


if __name__ == "__main__":
    main()
