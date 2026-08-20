#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_experiment_tracker.py — Passive experiment metrics recorder.

Design:
- Singleton instance: `tracker = ExperimentTracker()` at module level.
- All recording methods update in-memory counters AND append one JSONL line.
- No network / subprocess / heavy computation — pure I/O + dict ops.
- Thread-safe via a single lock (across both counters and file writes).
- Log files go to <project_root>/experiment_logs/ (created on first use).

Usage (in LLM_functions.py or mcp_deepseek_client.py):
    from skills.base.experiment_metrics.scripts._tracker_core import tracker
    tracker.record_first_round("need_tool")
    tracker.record_tool_call("base__weather__get_forecast", True, 0.15)
"""

import os
import sys
import json
import time
import threading
from pathlib import Path
from datetime import datetime

# ──────────────────────────────────────────────
# Resolve project root (directory of this file's great-grandparent: skills/base/experiment-metrics/scripts/ -> project root)
# ──────────────────────────────────────────────
_PROJECT_ROOT = Path(__file__).resolve().parents[4]
_LOG_DIR = _PROJECT_ROOT / "experiment_logs"


class ExperimentTracker:
    """Singleton experiment event recorder."""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self, session_id: str = None):
        if self._initialized:
            return
        with self._lock:
            if self._initialized:
                return
            self._initialized = True

        # ── Session ident ──
        self.session_id = session_id or f"exp_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        # ── Log file (lazy‑create on first event) ──
        self._log_path: Path = None
        self._log_fh = None

        # ── In-memory counters ──
        self.cache_checks = 0          # total cache lookups
        self.cache_hits_serial = 0     # serial task cache hits
        self.cache_hits_parallel = 0   # parallel task cache hits
        self.cache_misses = 0

        self.first_round_total = 0
        self.first_round_direct = 0   # status == "direct_answer"
        self.first_round_need_tool = 0

        self.deep_think_triggered = 0
        self.deep_think_reasons = {}   # reason → count

        self.fallback_triggered = 0
        self.fallback_reasons = {}

        self.router_calls = 0
        self.router_intents = {}       # rough intent → count (capped at 50 different intents)

        self.tool_calls_total = 0
        self.tool_calls_success = 0
        self.tool_calls_fail = 0
        self.tool_counts = {}          # tool_name → {ok, fail}

        self.execution_complete = 0
        self.execution_max_rounds = 0
        self.execution_direct = 0
        self.execution_other = 0

        self.total_rounds = 0
        self.long_chain_count = 0      # queries that ran ≥5 rounds
        self.long_chain_success = 0    # of those, how many ended with DIRECT_ANSWER

        # ── Token counters ──
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.total_tokens = 0

        # ── Cache-hit token counters (token-weighted cache metrics) ──
        # A `cache_check` emitted right after a `token_usage` is correlated to that call:
        # its prompt tokens count as cache-hit (or cache-miss) tokens.
        self._last_token_usage = None          # most recent token_usage, for correlation
        self.cache_hit_prompt_tokens = 0       # prompt tokens of cache-hit calls
        self.cache_miss_prompt_tokens = 0      # prompt tokens of cache-miss calls
        self.cache_token_pairs = 0             # number of cache_check ↔ token_usage correlations made

        # ── Per-query tracking ──
        self._query_idx = -1
        self._queries = []               # list of {idx, text, cache_hit, tokens}
        self._query_begin_tokens = 0
        self._current_query_text = ""

        self._start_time = time.monotonic()

    # ── helpers ──

    def set_session_id(self, sid: str):
        """Update session ID after init (aligns log filename with conversation session)."""
        with self._lock:
            if sid == self.session_id:
                return
            # Close current log if open
            if self._log_fh:
                self._log_fh.close()
                self._log_fh = None
            self.session_id = sid
            # Next _emit will create a new log with the new name

    def _open_log(self):
        """Lazy‑open the log file."""
        _LOG_DIR.mkdir(parents=True, exist_ok=True)
        self._log_path = _LOG_DIR / f"{self.session_id}.jsonl"
        self._log_fh = open(self._log_path, "a", encoding="utf-8")

    def _emit(self, event: dict):
        """Append one JSON line to the log file."""
        try:
            if self._log_fh is None:
                self._open_log()
            event["ts"] = time.time()
            event["session"] = self.session_id
            self._log_fh.write(json.dumps(event, ensure_ascii=False) + "\n")
            self._log_fh.flush()
        except Exception:
            pass  # fail‑safe: never break the host pipeline

    # ── public recording methods ──

    def record_first_round(self, status: str):
        """
        status: "direct_answer" | "need_tool" | "error"
        """
        with self._lock:
            self.first_round_total += 1
            if status == "direct_answer":
                self.first_round_direct += 1
            elif status == "need_tool":
                self.first_round_need_tool += 1
            self._emit({
                "event": "first_round",
                "status": status,
            })

    def record_deep_think(self, triggered: bool, reason: str = ""):
        """
        triggered: True if deep_think was invoked, False if not (recording why not).
        reason: e.g. "timeout", "too_many_tools", "status_not_direct", "skipped"
        """
        with self._lock:
            if triggered:
                self.deep_think_triggered += 1
            r = reason or ("triggered" if triggered else "not_triggered")
            self.deep_think_reasons[r] = self.deep_think_reasons.get(r, 0) + 1
            self._emit({
                "event": "deep_think",
                "triggered": triggered,
                "reason": r,
            })

    def record_fallback(self, reason: str):
        """
        reason: e.g. "deep_think_failed", "second_attempt_failed", "no_suitable_tools"
        """
        with self._lock:
            self.fallback_triggered += 1
            self.fallback_reasons[reason] = self.fallback_reasons.get(reason, 0) + 1
            self._emit({
                "event": "fallback",
                "reason": reason,
            })

    def record_router_call(self, intent: str, round_num: int):
        with self._lock:
            self.router_calls += 1
            # keep a sample of intents (cap at 50 keys)
            if len(self.router_intents) < 50:
                self.router_intents[intent[:80]] = self.router_intents.get(intent[:80], 0) + 1
            self._emit({
                "event": "router_call",
                "intent": intent[:200],
                "round": round_num,
            })

    def record_tool_call(self, tool_name: str, success: bool, duration_ms: float = 0):
        with self._lock:
            self.tool_calls_total += 1
            if success:
                self.tool_calls_success += 1
            else:
                self.tool_calls_fail += 1
            if tool_name not in self.tool_counts:
                self.tool_counts[tool_name] = {"ok": 0, "fail": 0}
            if success:
                self.tool_counts[tool_name]["ok"] += 1
            else:
                self.tool_counts[tool_name]["fail"] += 1
            self._emit({
                "event": "tool_call",
                "tool": tool_name,
                "success": success,
                "duration_ms": round(duration_ms, 3),
            })

    def record_cache_check(self, query_hash: str, hit: bool, parallel: bool = False):
        with self._lock:
            self.cache_checks += 1
            if hit:
                if parallel:
                    self.cache_hits_parallel += 1
                else:
                    self.cache_hits_serial += 1
            else:
                self.cache_misses += 1

            # ── Correlate with the most recent token_usage event ──
            # The API call (token_usage) is recorded a few ms before the cache check,
            # so if the last token_usage is within a 100 ms window we count its prompt
            # tokens as cache-hit / cache-miss tokens. Consumed after matching once.
            cached_prompt = 0
            if self._last_token_usage is not None:
                diff_ms = (time.time() - self._last_token_usage["ts"]) * 1000
                if diff_ms < 100.0:
                    cached_prompt = self._last_token_usage["prompt_tokens"]
                    if hit:
                        self.cache_hit_prompt_tokens += cached_prompt
                    else:
                        self.cache_miss_prompt_tokens += cached_prompt
                    self.cache_token_pairs += 1
                    self._last_token_usage = None  # consume, avoid double counting

            self._emit({
                "event": "cache_check",
                "query_hash": query_hash[:16],
                "hit": hit,
                "parallel": parallel,
                "cached_prompt_tokens": cached_prompt,
            })

    def record_execution_complete(self, status: str, total_rounds: int):
        """
        status: "DIRECT_ANSWER" | "FALLBACK" | "MAX_ROUNDS" | None
        """
        with self._lock:
            self.execution_complete += 1
            self.total_rounds += total_rounds
            if status == "DIRECT_ANSWER":
                self.execution_direct += 1
            elif total_rounds >= 20:  # MAX_ROUNDS_PER_QUERY
                self.execution_max_rounds += 1
            else:
                self.execution_other += 1
            if total_rounds >= 5:
                self.long_chain_count += 1
                if status == "DIRECT_ANSWER":
                    self.long_chain_success += 1
            self._emit({
                "event": "execution_complete",
                "status": status or "unknown",
                "rounds": total_rounds,
                "is_long_chain": total_rounds >= 5,
            })

    def record_token_usage(self, prompt_tokens: int = 0, completion_tokens: int = 0, total_tokens: int = 0):
        """Record token consumption from an API response (prompt/completion/total)."""
        with self._lock:
            self.total_prompt_tokens += prompt_tokens
            self.total_completion_tokens += completion_tokens
            self.total_tokens += total_tokens
            self._emit({
                "event": "token_usage",
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
            })
            # Keep the most recent call for cache_check correlation
            self._last_token_usage = {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "ts": time.time(),
            }

    # ── Per-query tracking ──

    def begin_query(self, query_text: str = ""):
        """Mark the start of a new user query. Must be paired with end_query()."""
        with self._lock:
            self._query_idx += 1
            self._query_begin_tokens = self.total_tokens
            self._current_query_text = query_text[:200]
            self._emit({
                "event": "query_begin",
                "query_idx": self._query_idx,
                "text": self._current_query_text,
            })

    def end_query(self, cache_hit: bool):
        """
        Mark the end of the current query.
        cache_hit = True  → first round answered directly (no tools needed).
        cache_hit = False → needed tool pipeline.
        """
        with self._lock:
            tokens = self.total_tokens - self._query_begin_tokens
            entry = {
                "idx": self._query_idx,
                "text": self._current_query_text,
                "cache_hit": cache_hit,
                "tokens": tokens,
            }
            self._queries.append(entry)
            self._emit({
                "event": "query_end",
                "query_idx": self._query_idx,
                "cache_hit": cache_hit,
                "tokens_used": tokens,
            })

    def get_query_log(self) -> list:
        """Return per-query breakdown list."""
        with self._lock:
            return list(self._queries)

    # ── summary ──

    def summary(self) -> dict:
        """Return current in-memory counters as a flat dict (no I/O)."""
        with self._lock:
            total_queries = self.first_round_total
            need_tool_queries = self.first_round_need_tool
            return {
                "session_id": self.session_id,
                "elapsed_sec": round(time.monotonic() - self._start_time, 2),
                "total_queries": total_queries,

                # Metric 4: Simple → direct answer rate
                "direct_answer_rate": round(self.first_round_direct / total_queries, 4) if total_queries else 0,
                "need_tool_rate": round(self.first_round_need_tool / total_queries, 4) if total_queries else 0,

                # Metric 5: Complex → deep_think trigger rate (relative to need_tool queries)
                "deep_think_triggered": self.deep_think_triggered,
                "deep_think_rate": round(self.deep_think_triggered / need_tool_queries, 4) if need_tool_queries else 0,

                # Metric 6: Fallback rate
                "fallback_triggered": self.fallback_triggered,
                "fallback_rate": round(self.fallback_triggered / total_queries, 4) if total_queries else 0,

                # Metric 7: INTERNAL_ROUTER trigger rate (router_calls per need_tool query)
                "router_calls": self.router_calls,
                "router_calls_per_query": round(self.router_calls / need_tool_queries, 4) if need_tool_queries else 0,

                # Metric 8: Tool call success rate
                "tool_calls_total": self.tool_calls_total,
                "tool_success_rate": round(self.tool_calls_success / self.tool_calls_total, 4) if self.tool_calls_total else 0,

                # Metric 1 & 2: Cache hit rates (null = no cache layer active)
                "cache_checks": self.cache_checks,
                "cache_hits_serial": self.cache_hits_serial,
                "cache_hits_parallel": self.cache_hits_parallel,
                "cache_misses": self.cache_misses,
                "cache_hit_rate": round((self.cache_hits_serial + self.cache_hits_parallel) / self.cache_checks, 4) if self.cache_checks else None,

                # Metric: cache hit token amount & ratio (token-weighted)
                # ratio = cache-hit prompt tokens / (hit + miss) prompt tokens; null = no correlation made
                "cache_hit_prompt_tokens": self.cache_hit_prompt_tokens,
                "cache_miss_prompt_tokens": self.cache_miss_prompt_tokens,
                "cache_token_pairs": self.cache_token_pairs,
                "cache_hit_token_ratio": round(self.cache_hit_prompt_tokens / (self.cache_hit_prompt_tokens + self.cache_miss_prompt_tokens), 4) if (self.cache_hit_prompt_tokens + self.cache_miss_prompt_tokens) else None,

                # Metric 3: Long chain (>5 rounds) success
                "long_chain_count": self.long_chain_count,
                "long_chain_success": self.long_chain_success,
                "long_chain_success_rate": round(self.long_chain_success / self.long_chain_count, 4) if self.long_chain_count else 0,

                # Token usage
                "total_tokens": self.total_tokens,
                "total_prompt_tokens": self.total_prompt_tokens,
                "total_completion_tokens": self.total_completion_tokens,
                "avg_tokens_per_query": round(self.total_tokens / self.first_round_total, 1) if self.first_round_total else 0,

                # Per-query breakdown
                "queries_total": len(self._queries),
                "cache_hit_count": sum(1 for q in self._queries if q["cache_hit"]),
                "cache_miss_count": sum(1 for q in self._queries if not q["cache_hit"]),
                "cache_hit_rate_queries": round(sum(1 for q in self._queries if q["cache_hit"]) / len(self._queries), 4) if self._queries else None,
                "per_query_breakdown": list(self._queries),

                # Execution summary
                "execution_direct": self.execution_direct,
                "execution_max_rounds": self.execution_max_rounds,
                "execution_other": self.execution_other,
                "avg_rounds": round(self.total_rounds / self.execution_complete, 2) if self.execution_complete else 0,
            }

    def close(self):
        with self._lock:
            if self._log_fh:
                self._log_fh.close()
                self._log_fh = None

    def __del__(self):
        self.close()


# ── Module-level singleton ──
tracker = ExperimentTracker()
