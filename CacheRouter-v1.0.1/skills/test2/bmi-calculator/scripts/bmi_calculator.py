#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Compute Body Mass Index from height and weight, with the weight category. Keywords: BMI 体质指数 身高 体重 健康指数.
[scale-test placeholder] deterministic simulated output; created by generate_scale_skills.py for CacheRouter routing-scale experiments. Import-safe, no network / file side effects.
"""

import argparse
import json


def main():
    parser = argparse.ArgumentParser(description="Compute Body Mass Index from height and weight, with the weight category.")
    parser.add_argument("--height-cm", type=float, help="Height in centimeters", required=True)
    parser.add_argument("--weight-kg", type=float, help="Weight in kilograms", required=True)
    args = parser.parse_args()

    echo = {k: v for k, v in vars(args).items() if v is not None}
    result = {
        "skill": "bmi-calculator",
        "note": "scale-test placeholder (CacheRouter routing-scale experiment): simulated deterministic output.",
        "echo": echo,
    }
    print(json.dumps({"status": "success", "result": result}, ensure_ascii=False))


if __name__ == "__main__":
    main()
