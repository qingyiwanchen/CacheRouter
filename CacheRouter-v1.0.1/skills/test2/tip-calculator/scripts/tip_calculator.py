#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Calculate tip amount and per-person split for a restaurant bill. Keywords: 小费 账单 分摊 餐厅 结账.
[scale-test placeholder] deterministic simulated output; created by generate_scale_skills.py for CacheRouter routing-scale experiments. Import-safe, no network / file side effects.
"""

import argparse
import json


def main():
    parser = argparse.ArgumentParser(description="Calculate tip amount and per-person split for a restaurant bill.")
    parser.add_argument("--bill", type=float, help="Total bill amount", required=True)
    parser.add_argument("--tip-percent", type=float, help="Tip percentage, e.g. 15")
    parser.add_argument("--persons", type=int, help="Number of people to split between")
    args = parser.parse_args()

    echo = {k: v for k, v in vars(args).items() if v is not None}
    result = {
        "skill": "tip-calculator",
        "note": "scale-test placeholder (CacheRouter routing-scale experiment): simulated deterministic output.",
        "echo": echo,
    }
    print(json.dumps({"status": "success", "result": result}, ensure_ascii=False))


if __name__ == "__main__":
    main()
