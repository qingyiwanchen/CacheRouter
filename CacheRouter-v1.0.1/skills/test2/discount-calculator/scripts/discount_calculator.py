#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Compute the final price after applying a percentage discount to an item. Keywords: 折扣 优惠 折后价 打折 促销.
[scale-test placeholder] deterministic simulated output; created by generate_scale_skills.py for CacheRouter routing-scale experiments. Import-safe, no network / file side effects.
"""

import argparse
import json


def main():
    parser = argparse.ArgumentParser(description="Compute the final price after applying a percentage discount to an item.")
    parser.add_argument("--original-price", type=float, help="Original price of the item", required=True)
    parser.add_argument("--discount-percent", type=float, help="Discount percentage, e.g. 20")
    args = parser.parse_args()

    echo = {k: v for k, v in vars(args).items() if v is not None}
    result = {
        "skill": "discount-calculator",
        "note": "scale-test placeholder (CacheRouter routing-scale experiment): simulated deterministic output.",
        "echo": echo,
    }
    print(json.dumps({"status": "success", "result": result}, ensure_ascii=False))


if __name__ == "__main__":
    main()
