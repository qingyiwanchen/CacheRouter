---
name: experiment-metrics
description: >
  Passive experiment metrics recording and analysis tool.
  Records key decision events (first-round verdict, deep-think triggers, router calls, tool success, fallback, cache hits) to a local JSONL log file.
  Provides two MCP tools:
    - query_current_stats: Live summary from in-memory counters (no I/O).
    - compute_experiment_report: Full post-experiment analysis from the log file.
  The core tracker module (_tracker_core.py) is NOT an MCP tool itself; it is a shared module that the main agent harness imports to record events.
---

# Experiment Metrics Tracker

## Purpose

This skill provides passive monitoring for agent experiments. It records key events at runtime to a JSONL log file (`experiment_logs/`), keeping track of the following metrics:

| # | Metric | Data Source |
|---|--------|-------------|
| 1 | Serial task cache hit rate | `cache_check` events |
| 2 | Parallel task cache hit rate | `cache_check` events (parallel flag) |
| 3 | Long conversation success rate | `conversation_round` + `execution_complete` events |
| 4 | Simple question → direct answer rate | `first_round` events |
| 5 | Complex question → deep_think trigger rate | `deep_think` events |
| 6 | Unanswerable → fallback trigger rate | `fallback` events |
| 7 | Tricky question → INTERNAL_ROUTER rate | `router_call` events |
| 8 | Tool call success rate | `tool_call` events |

## Zero-overhead design

- All recording is **append-only JSONL** (single file write per event, no locks). Typical latency: <0.1 ms per event.
- The tracker makes **no network calls, no API requests, no subprocess calls**.
- In-memory counters are updated alongside file writes at negligible cost.
- The optional query‑cache layer is **disabled by default** and only activates when explicitly initialized.

## Import from main harness

To enable tracking, add this ONE line near the top of `LLM_functions.py`:

```python
from skills.base.experiment_metrics.scripts._tracker_core import tracker
```

Then insert the lightweight recording calls at the designated decision points (see hook guide below).

## Recording hooks (minimal)

```python
# After first_round_inference returns:
tracker.record_first_round(status=result["status"])

# When deep_think is about to be called:
tracker.record_deep_think(triggered=True, reason=f"elapsed={elapsed:.1f}s, tools={tool_count}")

# When fallback is generated:
tracker.record_fallback(reason="deep_think_failed")

# When INTERNAL_ROUTER is called:
tracker.record_router_call(intent=intent_summary, round_num=round_count)

# After any MCP tool call:
tracker.record_tool_call(tool_name=name, success=True, duration_ms=elapsed)

# When checking query cache:
tracker.record_cache_check(query_hash=query_hash, hit=True, parallel=False)
```

## Log file location

`<project_root>/experiment_logs/experiment_<session_id>.jsonl`
