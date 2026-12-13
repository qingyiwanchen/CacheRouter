#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Compute the great-circle distance in kilometers between two coordinates. Keywords: 距离 经纬度 两地 公里 测距.
[scale-test placeholder] deterministic simulated output; created by generate_scale_skills.py for CacheRouter routing-scale experiments. Import-safe, no network / file side effects.
"""

import argparse
import json


def main():
    parser = argparse.ArgumentParser(description="Compute the great-circle distance in kilometers between two coordinates.")
    parser.add_argument("--lat1", type=float, help="Latitude of point 1", required=True)
    parser.add_argument("--lon1", type=float, help="Longitude of point 1", required=True)
    parser.add_argument("--lat2", type=float, help="Latitude of point 2", required=True)
    parser.add_argument("--lon2", type=float, help="Longitude of point 2", required=True)
    args = parser.parse_args()

    echo = {k: v for k, v in vars(args).items() if v is not None}
    result = {
        "skill": "distance-calculator",
        "note": "scale-test placeholder (CacheRouter routing-scale experiment): simulated deterministic output.",
        "echo": echo,
    }
    print(json.dumps({"status": "success", "result": result}, ensure_ascii=False))


if __name__ == "__main__":
    main()
