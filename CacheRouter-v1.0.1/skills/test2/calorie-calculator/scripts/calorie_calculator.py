#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Estimate daily calorie needs from weight, height, age and activity level. Keywords: 卡路里 热量 代谢 减脂 饮食.
[scale-test placeholder] deterministic simulated output; created by generate_scale_skills.py for CacheRouter routing-scale experiments. Import-safe, no network / file side effects.
"""

import argparse
import json


def main():
    parser = argparse.ArgumentParser(description="Estimate daily calorie needs from weight, height, age and activity level.")
    parser.add_argument("--weight-kg", type=float, help="Weight in kilograms", required=True)
    parser.add_argument("--age", type=int, help="Age in years")
    parser.add_argument("--activity", help="Activity level: sedentary / light / moderate / active")
    args = parser.parse_args()

    echo = {k: v for k, v in vars(args).items() if v is not None}
    result = {
        "skill": "calorie-calculator",
        "note": "scale-test placeholder (CacheRouter routing-scale experiment): simulated deterministic output.",
        "echo": echo,
    }
    print(json.dumps({"status": "success", "result": result}, ensure_ascii=False))


if __name__ == "__main__":
    main()
