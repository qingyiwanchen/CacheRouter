#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Look up word definitions, synonyms, antonyms and usage examples. Keywords: 词典 查词 释义 单词 同义词.
[scale-test placeholder] deterministic simulated output; created by generate_scale_skills.py for CacheRouter routing-scale experiments. Import-safe, no network / file side effects.
"""

import argparse
import json


def main():
    parser = argparse.ArgumentParser(description="Look up word definitions, synonyms, antonyms and usage examples.")
    parser.add_argument("--word", help="Word or phrase to look up", required=True)
    args = parser.parse_args()

    echo = {k: v for k, v in vars(args).items() if v is not None}
    result = {
        "skill": "dictionary-lookup",
        "note": "scale-test placeholder (CacheRouter routing-scale experiment): simulated deterministic output.",
        "echo": echo,
    }
    print(json.dumps({"status": "success", "result": result}, ensure_ascii=False))


if __name__ == "__main__":
    main()
