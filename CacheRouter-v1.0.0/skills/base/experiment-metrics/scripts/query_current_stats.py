#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MCP tool: query_live_statistics — read live experiment counters (no I/O).
The model is NOT expected to call this during normal conversation.
Use it during experimental evaluation to check current progress.
"""
import argparse
import json
import sys
from pathlib import Path

# Import tracker singleton (add parent to sys.path to ensure importability)
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from _tracker_core import tracker


def main():
    parser = argparse.ArgumentParser(
        description="Query the current accumulated experiment statistics from in-memory counters (no I/O)."
    )
    parser.add_argument(
        "--format", type=str, default="json", choices=["json", "table"],
        help="Output format: json (default) or table"
    )
    args = parser.parse_args()

    stats = tracker.summary()

    if args.format == "json":
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    else:
        # Simple human-readable table
        cache_rate = stats.get('cache_hit_rate')
        cache_rate_str = f"{cache_rate:>7.2%}" if cache_rate is not None else "  (no data)"
        tok_ratio = stats.get('cache_hit_token_ratio')
        tok_ratio_str = f"{tok_ratio:>7.2%}" if tok_ratio is not None else "  (no data)"
        hit_pt = stats.get('cache_hit_prompt_tokens', 0)
        miss_pt = stats.get('cache_miss_prompt_tokens', 0)
        tok_detail = f"({hit_pt:,} hit / {hit_pt + miss_pt:,} pt)" if (hit_pt + miss_pt) else "(no correlation)"
        lines = [
            "╔════════════════════════════════════════════════════════╗",
            f"║  Experiment Metrics  ({stats['session_id']})             ║",
            "╠════════════════════════════════════════════════════════╣",
            f"║ Elapsed: {stats['elapsed_sec']:>8.1f}s                                        ║",
            f"║ Total queries: {stats['total_queries']}                                          ║",
            "╠════════════════════════════════════════════════════════╣",
            f"║ 4. Direct answer rate : {stats['direct_answer_rate']:>7.2%}                         ║",
            f"║ 5. Deep think rate    : {stats['deep_think_rate']:>7.2%}                         ║",
            f"║ 6. Fallback rate      : {stats['fallback_rate']:>7.2%}                         ║",
            f"║ 7. Router calls/query : {stats['router_calls_per_query']:>7.2f}                          ║",
            f"║ 8. Tool success rate  : {stats['tool_success_rate']:>7.2%}                         ║",
            f"║ 1/2. Cache hit rate   : {cache_rate_str:>7}                          ║",
            f"║  Token cache hit rate : {tok_ratio_str:>7} {tok_detail:<28}║",
            f"║ 3. Long chain success : {stats['long_chain_success_rate']:>7.2%}                         ║",
            "╠════════════════════════════════════════════════════════╣",
            f"║ Avg rounds: {stats['avg_rounds']:>5.2f}                                             ║",
            "╚════════════════════════════════════════════════════════╝",
        ]
        print("\n".join(lines))


if __name__ == "__main__":
    main()
