#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Convert an amount from one currency to another at the latest exchange rates. Keywords: 货币换算 兑换 汇率转换 金额.
[scale-test placeholder] deterministic simulated output; created by generate_scale_skills.py for CacheRouter routing-scale experiments. Import-safe, no network / file side effects.
"""

import argparse
import json


def main():
    parser = argparse.ArgumentParser(description="Convert an amount from one currency to another at the latest exchange rates.")
    parser.add_argument("--amount", type=float, help="Amount to convert", required=True)
    parser.add_argument("--src", help="Source currency code, e.g. USD")
    parser.add_argument("--dst", help="Target currency code, e.g. CNY")
    args = parser.parse_args()

    echo = {k: v for k, v in vars(args).items() if v is not None}
    result = {
        "skill": "currency-converter",
        "note": "scale-test placeholder (CacheRouter routing-scale experiment): simulated deterministic output.",
        "echo": echo,
    }
    print(json.dumps({"status": "success", "result": result}, ensure_ascii=False))


if __name__ == "__main__":
    main()
