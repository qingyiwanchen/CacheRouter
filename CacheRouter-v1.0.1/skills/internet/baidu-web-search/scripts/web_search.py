#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
web_search skill based on Baidu Qianfan AI Search
- Imports baidu_QIANFAN_API_KEY from apikey.py in the root directory
- 100 free calls per day; 0.036 yuan per call beyond that
- Supports intelligent summary + original search result traceability
- Does not modify sys.stdout, ensuring normal MCP communication
- Returns 10 results by default, maximizing the information per call
"""

import argparse
import json
import sys
import os
import urllib.request
import urllib.error

# ================= Add the project root directory to sys.path =================
script_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(script_dir))))
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

# ================= Import the API Key =================
try:
    from apikey import baidu_QIANFAN_API_KEY
except ImportError:
    baidu_QIANFAN_API_KEY = None
    print("[WARNING] apikey.py or baidu_QIANFAN_API_KEY variable not found", file=sys.stderr)

DEFAULT_TIMEOUT = 30
DEFAULT_MAX_RESULTS = 10          # Changed to 10 for the best cost-effectiveness
API_URL = "https://qianfan.baidubce.com/v2/ai_search/chat/completions"


def search_baidu(query: str, max_results: int, timeout: int) -> dict:
    """
    Call the Baidu Qianfan AI Search API.
    Return structure: {"summary": "...", "results": [...]}
    """
    if not baidu_QIANFAN_API_KEY:
        raise Exception(
            "baidu_QIANFAN_API_KEY is not configured.\n"
            "Please set baidu_QIANFAN_API_KEY = 'your_key' in apikey.py under the project root directory.\n"
            "How to obtain: Baidu AI Cloud Console -> Security Authentication -> Create API Key"
        )

    # Build the request body
    payload = {
        "messages": [{"role": "user", "content": query}],
        "stream": False,
        "search_source": "baidu_search_v2",
        "resource_type_filter": [{"type": "web", "top_k": max_results}],
        "enable_deep_search": True,
    }
    headers = {
        "Authorization": f"Bearer {baidu_QIANFAN_API_KEY}",
        "Content-Type": "application/json",
    }

    req = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_data = resp.read().decode("utf-8")
            data = json.loads(raw_data)
    except urllib.error.URLError as e:
        raise Exception(f"Network request failed: {e.reason}")
    except json.JSONDecodeError as e:
        raise Exception(f"Failed to parse the data returned by the API: {e}")
    except Exception as e:
        raise Exception(f"Request exception: {str(e)}")

    # Handle error codes returned by the API
    if "error" in data:
        raise Exception(f"API error: {data['error'].get('message', 'Unknown error')}")
    if "code" in data and data["code"] != 0:
        raise Exception(f"API error (code={data['code']}): {data.get('message', 'Unknown error')}")

    # Extract the intelligent summary
    summary = ""
    if data.get("choices") and len(data["choices"]) > 0:
        summary = data["choices"][0].get("message", {}).get("content", "")

    # Extract the original search results
    results = []
    references = data.get("references", [])
    if references:
        for ref in references[:max_results]:
            results.append({
                "title": ref.get("title", ""),
                "link": ref.get("url", ""),
                "snippet": ref.get("content", "")[:200],
            })

    # Intelligently handle empty results
    if not summary and results:
        summary = f"The related search results are as follows ({len(results)} in total)"
    elif not results and not summary:
        summary = "No web information related to the query was found. Try a different keyword or confirm whether the information is up to date."
        results = [{
            "title": "No search results",
            "link": "",
            "snippet": "No related web pages found; please try other keywords."
        }]

    return {"summary": summary, "results": results}


def main():
    parser = argparse.ArgumentParser(description="Baidu Qianfan AI Search")
    parser.add_argument("--query", required=True, help="Search keyword")
    parser.add_argument("--max-results", type=int, default=DEFAULT_MAX_RESULTS,
                        help=f"Number of results to return (default {DEFAULT_MAX_RESULTS}, maximum 10)")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT,
                        help=f"Request timeout in seconds (default {DEFAULT_TIMEOUT})")
    args = parser.parse_args()

    # Force the value to be within 1~10
    max_results = max(1, min(args.max_results, 10))
    timeout = max(1, args.timeout)

    try:
        result = search_baidu(args.query, max_results, timeout)
        output = {
            "status": "success",
            "result": {
                "query": args.query,
                "summary": result["summary"],
                "results": result["results"],
            }
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
    except Exception as e:
        print(json.dumps({"status": "error", "message": str(e)}))


if __name__ == "__main__":
    main()