# CacheRouter: A Dual-Path Tool Routing Architecture with Cache-Preserving Main-Model Isolation for Long-Tail

A multi-turn conversational AI harness with **MCP (Model Context Protocol)** tool integration, designed for LLMs that support cache-hit mechanisms (e.g., DeepSeek). It decomposes complex queries, selects and invokes external tools, and triggers deep thinking for hard problems.

---

## Architecture

```
User Query
    │
    ▼
┌──────────────────────────┐
│  First Round Inference   │  ← LLM decides: direct_answer or need_tool?
│  (TOOL_WHICH_WOULD_BE_USED, tool_choice="none") │
└────────────┬─────────────┘
             │ need_tool
             ▼
┌──────────────────────────┐
│  MCP Gateway (stdio)     │  ← auto-started by the client
└────────────┬─────────────┘
             ▼
┌──────────────────────────┐
│  Tool Execution Loop     │  ← main model: fixed core tools + INTERNAL_ROUTER
│  (parallel tool calls)   │
└───────┬──────────┬───────┘
        │          │
        ▼          ▼
  normal tools   INTERNAL_ROUTER
        │          │
        │          ▼
        │   ┌──────────────────────────┐
        │   │ Sub-model (fast caller)  │ ← refreshes full tool list,
        │   │ Blacklist → Whitelist →  │    Top-K → Yellowlist,
        │   │ Top-K → Yellowlist       │    calls ONE tool, returns result
        │   └──────────────────────────┘
        │
        ▼
     ┌───────────────┐
     │ Should trigger│──No──▶ Return final answer
     │ deep thinking?│
     └───────┬───────┘
             │ Yes (any of 3 conditions)
             ▼
┌──────────────────────────┐
│  Deep Thinking           │  ← Re-plan with deeper reasoning
│  (then re-enter loop)    │
└────────────┬─────────────┘
             │ still fails
             ▼
┌──────────────────────────┐
│  Fallback Answer         │  ← Honest reply about limitations
└──────────────────────────┘
```

### Deep Thinking Trigger (3 conditions, OR logic)

| # | Condition | Threshold | Purpose |
|---|-----------|-----------|---------|
| 1 | `status != "DIRECT_ANSWER"` | MAX_ROUNDS / tool errors | Catch failed first attempts |
| 2 | `elapsed > 60s` | `ENDURANCE_TIME_PER_LOOP` | Heavy computation timeout |
| 3 | `>= 4 rounds with tool calls` | Current turn only | Fragmented exploration |

---

## Available Tools (Skills)

| Skill | Package | What It Does |
|-------|---------|-------------|
| **rag-search** | `base` | Keyword search across local `.txt` documents in `Rag_projects/` |
| **experiment-metrics** | `base` | Passive JSONL event recorder (internal, used by the tracker) |
| **weather-location** | `geography` | Real-time weather + reverse geocoding via Open-Meteo API |
| **code-runner** | `computer-program` | Write code to a file and execute it (Python `.py` + Shell `.sh`) |
| **python-executor** | `computer-program` | Sandboxed Python execution (network, files, calculations) |
| **file-operator** | `computer-program` | File CRUD operations (read/write/copy/delete/list) |
| **skill-builder** | `computer-program` | Auto-create new MCP skills from Python functions (bootstrapping) |
| **run-solve-hamilton-system** | `energy-preserving-method` | Solve Hamiltonian / Lorentz systems with energy-preserving methods |
| **web-search** | `internet` | Web search via Baidu Qianfan AI Search API |

**Generated tools** — `skill-builder` can persist newly created skills into any package (e.g. `skills/other/`). Earlier runs generated `say_hello`, `greet`, `calc`, `batch_process`, `generate_report` there.

### RAG Data Sources

| Project Folder | Content |
|----------------|---------|
| `rag_project1` | BUPT (Beijing University of Posts and Telecommunications) introduction |
| `rag_project2` | School of Mathematical Sciences at BUPT |

---

## Quick Start

**Linux / WSL:**
```bash
python3 deep_running.py
```

**Windows** (Anaconda Prompt):
```bash
python show_web_ui.py    # Web UI at http://localhost:8080
python deep_running.py   # CLI debug launcher
```

### Prerequisites

- Python 3.10+
- Only one extra package is required: `pip install "mcp[cli]>=1.28.1,<2"` (requests is pre-installed in Anaconda)
- `requirements_CacheRouter.txt` is a full environment snapshot from the development machine (pip freeze), not a minimal dependency list

### 1. Set API Key

Create `apikey.py` in the project root:

```python
deepseek_apikey = "sk-..."   # LLM API key (name required by LLM_functions.py)
```

The harness talks to an OpenAI-compatible chat-completions endpoint and is not tied to any specific vendor — it only assumes the endpoint supports cache hits. DeepSeek is the endpoint used during development.

### 2. Run the Client (gateway is auto-started)

The client spawns `gateway_server.py` as an MCP stdio subprocess itself — no separate gateway terminal is needed.

```bash
python3 mcp_deepseek_client.py \
  --packages base,geography,computer-program,other \
  --packages-agent base,geography \
  --max-rounds 30 \
  --initial-query "What is the weather in Beijing today?"
```

Options:

| Flag | Meaning |
|------|---------|
| `--packages` | Skill packages the gateway loads (comma-separated; `""` = none) |
| `--packages-agent` | Packages the **main model** can call directly; tools outside it are only reachable via `INTERNAL_ROUTER` |
| `--max-rounds` | Maximum conversation turns (0 = unlimited) |
| `--initial-query` | Preset first question |
| `--session-id` | Resume a saved session from `sessions.db` |

Multi-query batch via stdin (end with `\`):

```bash
echo -e "Weather in Beijing\nWeather in Shanghai\n\\" | python3 mcp_deepseek_client.py ...
```

### 3. Web UI

```bash
python3 show_web_ui.py    # serves on http://localhost:8080
```

Session history with quick-jump dots, timestamps, copy-answer, pin/rename/delete sessions, and conversation search.

### 4. Debug Launcher

`deep_running.py` presets `INITIAL_QUERY`, `SESSION_ID`, `MAX_ROUNDS`, `PACKAGES_MCP` and `PACKAGES_AGENT` at the top of the file, then launches `mcp_deepseek_client.py` with the matching flags.

---

## Example Questions & Answers

*(Illustrative outputs from earlier runs.)*

**1. Simple weather query**
> Q: What is the weather in Beijing today?
>
> A: Beijing weather today: temperature 32°C, relative humidity 55%, wind speed 12 km/h, cloud cover 30%, precipitation probability 10%. Feels-like temperature approximately 35°C.
> *Tools: `weather-location` ×1 · direct_answer*

**2. RAG document search**
> Q: Search for sentences containing 'BUPT' in rag_project1.
>
> A: Found sentences in the university introduction: "BUPT is a national key university directly under the Ministry of Education...", "BUPT has two campuses...", "BUPT is renowned for its strengths in information and communication technology..."
> *Tools: `rag-search-test1__rag_query` ×1 · direct_answer*

**3. Multi-city comparison (deep thinking triggered)**
> Q: Check the weather in Beijing, Shanghai, Guangzhou, and Shenzhen — tell me which city is the hottest.
>
> A: Guangzhou is the hottest at 36°C. Southern cities are hot and humid; northern cities are hot and dry.
> *Tools: `weather-location` ×4 · Deep thinking: YES (elapsed timeout) · Total tokens: ~35k*

**4. Cross-tool complex query**
> Q: Check weather for three cities, rank them with Python, search the hottest city in rag_project1, write everything to tmp/city_report.txt.
>
> A: 1) Guangzhou 36°C > Shanghai 34°C > Beijing 32°C; 2) "Guangzhou" not found in rag_project1 (it contains a BUPT introduction); 3) report written to `tmp/city_report.txt`.
> *Tools: `weather-location` ×3 · `python-executor` · `rag_query` · `file-operator` · Deep thinking: YES · complete*

**5. Code generation + execution**
> Q: Write a Python program to compute the first 20 Fibonacci numbers and run it.
>
> A: `[0, 1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377, 610, 987, 1597, 2584, 4181]`
> *Tools: `python-executor` ×1 · direct_answer*

**6. No tools needed**
> Q: What is the capital of France?
>
> A: The capital of France is **Paris**.
> *Tools: none · direct_answer*

**7. Unanswerable question (fallback)**
> Q: What is the weather on Mars tomorrow?
>
> A: Sorry, I cannot query the weather on Mars. The weather tool only supports Earth-based latitude/longitude coordinates (Open-Meteo API). For Earth locations, please provide a city name or coordinates.
> *Tools: none · fallback (no_suitable_tools)*

---

## Design Highlights

### Progressive Disclosure via INTERNAL_ROUTER

The main model does **not** see all tools — only tools from `--packages-agent` plus the `INTERNAL_ROUTER` meta-tool. When invoked, the router sub-model refreshes the full tool list from the gateway, applies its own filter pipeline, picks the best tool, calls it once, and returns the raw result to the main model. This keeps the main model's request prefix stable and prevents context pollution.

Filter order: **Blacklist** (hard block) → **Whitelist** (restrict to subset, if non-empty) → **Pre-selection Top-K** (relevance ranking, `INITIAL_TOP_K = 5`) → **Yellowlist** (soft-avoid the main model's own core tools; fallback to top-1 if everything is filtered).

### Two-Phase Max Rounds

```
MAX_ROUNDS_PER_QUERY = [5, 24]
```

- **Phase 1** (first attempt): max 5 rounds — prevents loops on simple queries
- **Phase 2** (after deep thinking): max 24 rounds — allows complex multi-hop reasoning

### Dual History Tracks

- `full_history` — complete message history for the LLM API (system prompt, user messages, assistant tool calls, tool results)
- `compressed_history` — per-turn Q&A summary without tool details, used only for first-round intent routing

### Skill Bootstrapping

The `skill-builder` tool lets the agent autonomously create new MCP skills from Python functions: it parses the function signature (AST), generates an `argparse`-based script with a `main()` entry, writes `SKILL.md`, and persists everything under the requested package. The gateway's hot reloader detects the new files within ~5 s — no restart needed.

### Hot Reload

`gateway_server.py` polls the skills root every `RELOAD_INTERVAL` (5 s) using file snapshots (mtime + size). On change it re-scans packages, rebuilds the tool registry and the package indexes (`tool_index/*.json`, written atomically), and cleans up orphan indexes. New/modified/removed tools take effect without restarting the service.

### Session Persistence

Sessions are stored in `sessions.db` (SQLite with pickle BLOBs). View or manage them with:

```bash
python3 read_sessions_db.py [session_id | list]
```

### Experiment Instrumentation

The `experiment-metrics` skill (`skills/base/experiment-metrics/scripts/_tracker_core.py`) passively records per-query events — token usage, first-round result, tool/router calls, deep-think triggers, fallbacks, cache checks — as JSONL lines. Logs are written to `<project_root>/experiment_logs/` (created on first use), one file per session. Runtime console logs go to `out.log`.

There are no dedicated experiment runner scripts in this version; experiments are driven directly through `mcp_deepseek_client.py` / `deep_running.py` with different `--packages` / `--packages-agent` / `--initial-query` settings, and the JSONL logs are analyzed afterwards.

---

## Key Configuration

| Parameter | Default | Where | Description |
|-----------|---------|-------|-------------|
| `ENDURANCE_TIME_PER_LOOP` | 60 s | `mcp_deepseek_client.py` | Deep-think timeout threshold |
| `MAX_ROUNDS_PER_QUERY` | `[5, 24]` | `LLM_functions.py` | [first attempt, after deep think] rounds |
| `INITIAL_TOP_K` | 5 | `LLM_functions.py` | Tools pre-selected per router call |
| `MAX_INTERNAL_ROUTER_PER_ROUND` | 3 | `LLM_functions.py` | Max `INTERNAL_ROUTER` calls per round |
| `ROUTER_BLACKLIST` | `[computer-program__file-operator__file_operator]` | `LLM_functions.py` | Tools the router must never call |
| `ROUTER_WHITELIST` | `[]` | `LLM_functions.py` | If non-empty, restrict router to matching tools |
| `ROUTER_YELLOWLIST` | `[]` | `LLM_functions.py` | User-defined soft-avoid patterns |
| `RELOAD_INTERVAL` | 5 s | `gateway_server.py` | MCP hot-reload polling interval |
| `DESC_TOKEN_LIMIT` | 560 | `gateway_server.py` | Tool description truncation limit |
| `SKILL_MD_DESC_MAX_LEN` | 5000 | `gateway_server.py` | SKILL.md long-description cap |

---

## Project Structure

```
CacheRouter-v1.0.0/
├── LICENSE # MIT License (Copyright (c) 2026 Haochen Li)
├── README.md # Project overview, setup, and usage guide
├── requirements_CacheRouter.txt # Python dependencies (MCP, requests, etc.)
├── apikey.py # API keys (LLM API, web-search) – you need to create this
├── common_functions.py # Shared utilities: logging, time, session DB, surrogate cleaning
├── LLM_functions.py # Core LLM interaction: first-round, execution loop, INTERNAL_ROUTER
├── mcp_deepseek_client.py # Main client entry point (multi-turn dialogue, gateway orchestration)
├── gateway_server.py # MCP gateway: tool scanning, registration, hot reload
├── deep_running.py # Debug launcher with preset parameters (quick testing)
├── show_web_ui.py # Zero‑dependency Web UI (http://localhost:8080)
├── read_sessions_db.py # Export session data from sessions.db
├── tool_selectors/ # Tool pre‑selection module
│ └── tool_selector_base.py # Keyword‑based relevance ranking (used by INTERNAL_ROUTER)
├── tool_index/ # Auto‑generated JSON indexes of all tools (gateway output)
│ ├── base.json
│ ├── computer-program.json
│ ├── energy-preserving-method.json
│ ├── geography.json
│ ├── internet.json
│ └── other.json
├── skills/ # All MCP skill packages (each subfolder is a package)
│ ├── base/ # Basic utilities
│ │ ├── package.json # Package metadata
│ │ ├── rag-search-test1/ # Local RAG retrieval (keyword matching)
│ │ │ ├── SKILL.md
│ │ │ └── scripts/rag_query.py
│ │ └── experiment-metrics/ # Passive JSONL event recorder (for internal use)
│ │ ├── SKILL.md
│ │ └── scripts/
│ │ ├── _tracker_core.py
│ │ ├── compute_experiment_report.py
│ │ └── query_current_stats.py
│ ├── computer-program/ # Code & file operations
│ │ ├── package.json
│ │ ├── code-runner/ # Write code to file and execute (Python/Shell)
│ │ │ ├── SKILL.md
│ │ │ └── scripts/code_runner.py
│ │ ├── file-operator/ # CRUD operations on files/directories
│ │ │ ├── SKILL.md
│ │ │ └── scripts/file_operator.py
│ │ ├── python-executor/ # Sandboxed Python execution (AST‑safe)
│ │ │ ├── SKILL.md
│ │ │ └── scripts/executor.py
│ │ └── skill-builder/ # Persist any Python function as a new MCP skill
│ │ ├── SKILL.md
│ │ └── scripts/builder.py
│ ├── geography/ # Location & weather
│ │ ├── package.json
│ │ └── weather_location/ # Open‑Meteo weather + reverse geocoding
│ │ ├── SKILL.md
│ │ └── scripts/weather_location.py
│ ├── internet/ # Web search
│ │ ├── package.json
│ │ └── baidu-web-search/ # Baidu Qianfan AI Search
│ │ ├── SKILL.md
│ │ └── scripts/web_search.py
│ ├── energy-preserving-method/ # Hamiltonian system solvers
│ │ ├── package.json
│ │ └── run_Solve_Hamilton_system/
│ │ ├── SKILL.md
│ │ └── scripts/
│ │ ├── run_Solve_HH.py # Hénon–Heiles solver wrapper
│ │ └── run_Solve_Lorentz.py # Lorentz system solver wrapper
│ └── other/ # Auto‑generated skills (skill‑builder puts new skills here)
│ └── package.json
├── Rag_projects/ # Local RAG data (text files for keyword search)
│ ├── rag_project1/ # BUPT university introduction
│ │ └── data/BUPT.txt
│ └── rag_project2/ # School of Mathematical Sciences at BUPT
│ └── data/The School of Mathematical Sciences.txt
├── coding_test/ # Test scripts for code‑runner and skill‑builder
│ ├── test1.py
│ ├── test2.py
│ ├── test3.sh
│ ├── Solve_HH.py # Original HH solver (referenced by wrapper)
│ └── Solve_Lorentz.py # Original Lorentz solver (referenced by wrapper)
└── CacheRouter experimental examples.pdf # Screenshots and outputs of all experiments
```

---

## Environment

- **OS**: Linux (WSL — Windows Subsystem for Linux) or Windows
- **Python**: 3.10+
- **LLM API**: OpenAI-compatible chat-completions endpoint with cache-hit support (developed against DeepSeek `deepseek-v4-flash`)
- **Protocol**: MCP (Model Context Protocol) over stdio
