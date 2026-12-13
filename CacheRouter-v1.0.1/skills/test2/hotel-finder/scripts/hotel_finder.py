#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Search hotels in a city with optional price and rating filters. Keywords: 酒店 住宿 预订 房价 民宿.
[scale-test placeholder] deterministic simulated output; created by generate_scale_skills.py for CacheRouter routing-scale experiments. Import-safe, no network / file side effects.
"""

import argparse
import json


def main():
    parser = argparse.ArgumentParser(description="Search hotels in a city with optional price and rating filters.")
    parser.add_argument("--city", help="City to search, e.g. Hangzhou", required=True)
    parser.add_argument("--max-price", type=float, help="Maximum price per night")
    args = parser.parse_args()

    echo = {k: v for k, v in vars(args).items() if v is not None}
    result = {
        "skill": "hotel-finder",
        "note": "scale-test placeholder (CacheRouter routing-scale experiment): simulated deterministic output.",
        "echo": echo,
    }
    print(json.dumps({"status": "success", "result": result}, ensure_ascii=False))


if __name__ == "__main__":
    main()
