#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Zero-dependency Web UI - session history, quick-jump dots, timestamps,
copy assistant answer, pin/rename/delete session, conversation search.
Visit http://localhost:8080 to use it.
"""

import os
import json
import asyncio
import pickle
import re
import sqlite3
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime

# ======================== Configuration ========================
HOST = "0.0.0.0"
PORT = 8080

#PACKAGES_MCP = ["computer-program", "geography", "base", "energy-preserving-method", "other"]
#PACKAGES_AGENT = ["computer-program", "geography", "energy-preserving-method", "base"]
PACKAGES_MCP = ["computer-program", "geography", "base", "energy-preserving-method", "other","test","test2","test-new"]
PACKAGES_AGENT = ["test"]

INITIAL_QUERY = ""
SESSION_ID = ""
# SESSION_ID = "session_20260719_223355"
# SESSION_ID = "new"

MAX_ROUNDS = 70

FIXED_MODE = SESSION_ID and SESSION_ID != "new"
EMPTY_MODE = SESSION_ID == ""
NEW_MODE = SESSION_ID == "new"
SESSION_META_FILE = "session_meta.json"
# ===================================================================

from common_functions import init_db, save_session, load_session, clean_surrogate
from mcp_deepseek_client import (
    first_round_only, continue_with_tools,
    FIRST_ROUND_SYSTEM, EXECUTION_SYSTEM,
)
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


# ============================================================
#  Display reconstruction
#  full_history is the RAW pipeline transcript: it contains first-round
#  drafts with [STATUS: ...] markers, injected "Now call tools..." prompts,
#  tool-call messages, etc. The live chat only ever shows the real user
#  question + the FINAL cleaned answer, but /api/session_messages re-renders
#  from full_history — so without this reconstruction the conversation
#  visibly changes every time you switch away and back.
# ============================================================

# Internal pipeline prompts that must never be rendered as user bubbles.
INTERNAL_USER_PROMPT_PREFIXES = (
    "Now call tools according to the reasoning outline above and provide answers.",
    "You are now in 'thinking mode'.",
    "Now call tools one by one according to the reasoning above and provide a detailed report.",
    "For the previous question, you could not obtain further information.",
)
STATUS_MARKER_RE = re.compile(r"\[STATUS:\s*(NEED_TOOLS|DIRECT_ANSWER)\s*\]", re.IGNORECASE)


def is_internal_user_prompt(content):
    c = (content or "").strip()
    return any(c.startswith(p) for p in INTERNAL_USER_PROMPT_PREFIXES)


def strip_status_markers(content):
    return STATUS_MARKER_RE.sub("", content or "").strip()


def reconstruct_visible_messages(full):
    """
    Rebuild the conversation exactly as the live chat shows it:
    - only REAL user questions are kept (internal pipeline prompts skipped)
    - for each question, only the LAST assistant message of that round is
      shown (the final answer; first-round drafts / tool-call frames dropped)
    - [STATUS: ...] markers are stripped from displayed text

    Returns a list of {"role", "content", "msg_index"} where msg_index is the
    position of the source message inside full_history (used by the frontend
    for search scroll and jump dots).
    """
    msgs = []
    cur_user = None
    cur_user_idx = -1
    last_assistant = None  # (full_idx, content)

    def flush():
        nonlocal cur_user, cur_user_idx, last_assistant
        if cur_user is None:
            return
        msgs.append({"role": "user", "content": cur_user, "msg_index": cur_user_idx})
        if last_assistant is not None:
            msgs.append({"role": "assistant", "content": last_assistant[1], "msg_index": last_assistant[0]})
        cur_user = None
        cur_user_idx = -1
        last_assistant = None

    for idx, msg in enumerate(full):
        role = msg.get("role", "")
        if role == "system":
            continue
        content = msg.get("content", "") or ""
        if role == "user":
            if is_internal_user_prompt(content):
                continue
            flush()
            cur_user = content
            cur_user_idx = idx
        elif role == "assistant" and content:
            # Keep only the LAST assistant message of the current round.
            last_assistant = (idx, strip_status_markers(content))
    flush()
    return msgs


# ---------- Session Manager ----------
class SessionManager:
    def __init__(self):
        self.sessions = {}
        self.current_session_id = None

    def get_or_create_session(self, session_id=None):
        if session_id and session_id in self.sessions:
            return session_id
        if session_id:
            full, comp = load_session(session_id)
            if full and comp:
                self.sessions[session_id] = {"full_history": full, "compressed_history": comp, "round_count": 0}
                return session_id
        new_id = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        self.sessions[new_id] = {
            "full_history": [{"role": "system", "content": EXECUTION_SYSTEM}],
            "compressed_history": [{"role": "system", "content": FIRST_ROUND_SYSTEM}],
            "round_count": 0,
        }
        return new_id

    def get_histories(self, sid): return self.sessions[sid]["full_history"], self.sessions[sid]["compressed_history"]
    def get_round_count(self, sid): return self.sessions[sid]["round_count"]
    def increment_round(self, sid): self.sessions[sid]["round_count"] += 1
    def reset_round(self, sid):
        if sid in self.sessions: self.sessions[sid]["round_count"] = 0; return True
        return False
    def save_session(self, sid):
        full, comp = self.get_histories(sid)
        save_session(sid, full, comp)

manager = SessionManager()

if FIXED_MODE:
    manager.get_or_create_session(SESSION_ID)
    manager.current_session_id = SESSION_ID
elif NEW_MODE:
    manager.current_session_id = manager.get_or_create_session(None)


async def handle_user_message_async(session_id: str, user_input: str) -> str:
    if MAX_ROUNDS > 0 and manager.get_round_count(session_id) >= MAX_ROUNDS:
        return f"Maximum conversation rounds reached ({MAX_ROUNDS})"
    user_input = clean_surrogate(user_input)
    full_h, comp_h = manager.get_histories(session_id)
    result = await first_round_only(comp_h, full_h, user_input)
    if result["status"] == "error":
        return f"Error: {result.get('message')}"
    if result["status"] == "complete":
        manager.increment_round(session_id); manager.save_session(session_id)
        return result["answer"]
    sp = StdioServerParameters(command="python", args=["gateway_server.py","--skills-root","skills","--packages",",".join(PACKAGES_MCP)])
    async with stdio_client(sp) as (rs, ws):
        async with ClientSession(rs, ws) as session:
            await session.initialize()
            tools_result = await session.list_tools()
            # Filter the main-model tool list by PACKAGES_AGENT (same rule as run_gateway_mode).
            if PACKAGES_AGENT is None:
                main_tools = list(tools_result.tools)
            else:
                allowed_set = set(PACKAGES_AGENT) if PACKAGES_AGENT else set()
                main_tools = [t for t in tools_result.tools if t.name.split("__")[0] in allowed_set]
            final = await continue_with_tools(comp_h, full_h, result["user_query"], result["first_answer"], session, main_tools, packages_agent=PACKAGES_AGENT)
    if final["status"] == "complete":
        manager.increment_round(session_id); manager.save_session(session_id)
        return final["answer"]
    return f"Tool execution failed: {final.get('message')}"


# ============================================================
#  HTML Template
# ============================================================

HTML_TEMPLATE = r"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title> Agent Assistant</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Segoe UI',system-ui,sans-serif;background:#eef1f5;height:100vh;display:flex}
.sidebar{width:0;overflow:hidden;background:#1e2a36;color:#ccc;display:flex;flex-direction:column;transition:width .25s ease;flex-shrink:0}
.sidebar.open{width:280px}
.sidebar-header{padding:18px 16px 12px;font-size:15px;font-weight:600;color:#fff;display:flex;justify-content:space-between;align-items:center}
.sidebar-header button{background:none;border:none;color:#aaa;font-size:18px;cursor:pointer;padding:2px 6px;border-radius:6px}
.sidebar-header button:hover{background:#2a3a4a;color:#fff}
.session-list{flex:1;overflow-y:auto;padding:4px 8px}
.session-item{padding:8px 10px;border-radius:8px;cursor:pointer;margin-bottom:2px;font-size:13px;color:#bbb;transition:.15s;border-left:3px solid transparent;display:flex;align-items:center;justify-content:space-between}
.session-item:hover{background:#2a3a4a;color:#eee}
.session-item.active{background:#2d3e50;color:#fff;border-left-color:#4a9eff}
.session-item .s-info{flex:1;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.session-item .s-date{font-size:11px;color:#666;margin-top:2px}
.session-item.pinned .s-date{color:#4a9eff}
.session-menu-btn{background:none;border:none;color:transparent;font-size:16px;cursor:pointer;padding:0 4px;border-radius:4px;flex-shrink:0;visibility:hidden}
.session-item:hover .session-menu-btn{visibility:visible;color:#888}
.session-menu-btn:hover{color:#fff;background:#3a4e62}
.session-list-empty{padding:30px 16px;text-align:center;color:#555;font-size:13px}
/* Search */
.search-wrap{padding:8px 12px;flex-shrink:0;position:relative}
.search-wrap input{width:100%;padding:8px 12px;border:1px solid #3a4e62;border-radius:8px;background:#15202b;color:#ddd;font-size:13px;outline:none;transition:.2s}
.search-wrap input:focus{border-color:#4a9eff;background:#1a2a3a}
.search-wrap input::placeholder{color:#666}
.search-results{flex:1;overflow-y:auto;padding:4px 8px}
.search-result-group{margin-bottom:8px;border-radius:8px;background:#1a2a3a;overflow:hidden}
.search-result-group.pinned-sr{border-left:3px solid #4a9eff}
.search-result-header{padding:8px 10px;font-size:12px;color:#999;cursor:pointer;display:flex;align-items:center;justify-content:space-between;transition:.15s}
.search-result-header:hover{background:#22354a;color:#ccc}
.search-result-header .sr-name{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:600;color:#bbb}
.search-result-header .sr-pin{color:#4a9eff;margin-right:4px;font-size:12px}
.search-result-header .sr-badge{font-size:10px;background:#2d3e50;padding:1px 6px;border-radius:8px;flex-shrink:0;margin-left:6px}
.search-match-item{padding:6px 10px 6px 18px;cursor:pointer;font-size:12px;color:#aaa;border-top:1px solid #1a2a3a;transition:.15s;line-height:1.5}
.search-match-item:hover{background:#22354a;color:#ddd}
.search-match-item .sm-role{font-size:10px;color:#4a9eff;margin-right:4px;text-transform:uppercase}
.search-match-item mark{background:#4a6a00;color:#ffe066;padding:0 1px;border-radius:2px}
.search-no-results{padding:24px 16px;text-align:center;color:#555;font-size:13px}
.main{flex:1;display:flex;flex-direction:column}
.header{background:#2d3e50;color:white;padding:14px 24px;display:flex;justify-content:space-between;align-items:center;flex-shrink:0}
.header-left{display:flex;align-items:center;gap:12px}
.menu-btn{background:none;border:none;color:#aaa;font-size:22px;cursor:pointer;padding:2px 6px;border-radius:6px}
.menu-btn:hover{background:#3a4e62;color:#fff}
.header-title{font-size:18px;font-weight:600}
.header .badge{font-size:12px;background:#4a6a85;padding:3px 10px;border-radius:20px}
.toolbar{padding:8px 24px;background:#f5f7fa;border-bottom:1px solid #e0e4ea;display:flex;justify-content:flex-end;gap:8px;flex-shrink:0}
.toolbar button{border:none;border-radius:14px;padding:5px 14px;font-size:12px;cursor:pointer;transition:.2s}
.clear-btn{background:#e74c3c;color:white}
.clear-btn:hover{background:#c0392b}
.new-btn{background:#3498db;color:white}
.new-btn:hover{background:#2980b9}
.chat-wrapper{flex:1;display:flex;overflow:hidden;position:relative}
.chat-area{flex:1;overflow-y:auto;padding:20px 28px;background:#fafcff;scroll-behavior:smooth}
.msg{margin-bottom:20px;display:flex;align-items:flex-start;gap:12px}
.msg.user{flex-direction:row-reverse}
.msg .avatar{width:34px;height:34px;border-radius:50%;background:#eef2f7;display:flex;align-items:center;justify-content:center;font-size:16px;flex-shrink:0}
.msg.user .avatar{background:#2d3e50;color:white}
.msg .bubble-wrap{max-width:72%;display:flex;flex-direction:column}
.msg .bubble{padding:12px 18px;border-radius:16px;background:white;box-shadow:0 1px 4px rgba(0,0,0,.06);line-height:1.6;white-space:pre-wrap;word-break:break-word}
.msg.user .bubble{background:#2d3e50;color:white;border-bottom-right-radius:4px}
.msg.assistant .bubble{background:#eef2f7;border-bottom-left-radius:4px}
.msg .timestamp{font-size:11px;color:#999;margin-top:4px;text-align:right}
.msg.user .timestamp{text-align:left;color:rgba(255,255,255,.6)}
.copy-btn{display:none;font-size:12px;color:#888;cursor:pointer;padding:2px 8px;border-radius:6px;align-self:flex-end;margin-top:4px;background:none;border:1px solid #d0d5dd}
.copy-btn:hover{background:#e0e4ea;color:#333}
.msg.assistant:hover .copy-btn{display:inline-block}
.jump-rail{width:36px;flex-shrink:0;background:#f5f7fa;border-left:1px solid #e0e4ea;display:flex;flex-direction:column;align-items:center;padding:16px 0;overflow-y:auto;gap:6px}
.jump-dot-wrapper{position:relative;display:flex;flex-direction:column;align-items:center}
.jump-dot{width:10px;height:10px;border-radius:50%;background:#d0d5dd;cursor:pointer;transition:.2s;flex-shrink:0;border:2px solid transparent}
.jump-dot:hover{background:#4a9eff;transform:scale(1.3);border-color:#fff}
.jump-dot.active-dot{background:#2d3e50}
.jump-label{display:none;position:absolute;right:20px;top:50%;transform:translateY(-50%);background:#1e2a36;color:#eee;font-size:11px;padding:3px 8px;border-radius:6px;white-space:nowrap;max-width:180px;overflow:hidden;text-overflow:ellipsis;pointer-events:none;z-index:10}
.jump-dot-wrapper:hover .jump-label{display:block}
.input-area{padding:14px 24px;border-top:1px solid #e0e4ea;background:white;display:flex;gap:10px;flex-shrink:0}
.input-area input{flex:1;padding:11px 18px;border:1px solid #dce3ec;border-radius:24px;font-size:14px;outline:none;transition:.2s}
.input-area input:focus{border-color:#2d3e50;box-shadow:0 0 0 3px rgba(45,62,80,.12)}
.input-area button{padding:11px 28px;background:#2d3e50;color:white;border:none;border-radius:24px;font-size:14px;font-weight:600;cursor:pointer;transition:.2s}
.input-area button:hover{background:#1f2d3a}
.input-area button:disabled{opacity:.5;cursor:not-allowed}
.loading{display:none;align-items:center;gap:8px;padding:8px 0;color:#888;font-size:13px}
.loading.show{display:flex}
.loading .dot{width:7px;height:7px;background:#2d3e50;border-radius:50%;animation:pulse 1.4s infinite}
.loading .dot:nth-child(2){animation-delay:.2s}
.loading .dot:nth-child(3){animation-delay:.4s}
@keyframes pulse{0%,80%,100%{opacity:.3}40%{opacity:1}}

/* Context menu */
.context-menu{position:fixed;background:#2a3a4a;color:#eee;border-radius:10px;padding:6px 0;min-width:150px;box-shadow:0 4px 16px rgba(0,0,0,.3);z-index:1000;display:none}
.context-menu .cm-item{padding:8px 16px;font-size:13px;cursor:pointer;display:flex;align-items:center;gap:8px;transition:.1s}
.context-menu .cm-item:hover{background:#3a4e62}
.context-menu .cm-item.danger{color:#e74c3c}
.context-menu .cm-item.danger:hover{background:#3d1a1a}

/* History toggle */
.history-bar{background:#f0f4fa;border-bottom:1px solid #d0d8e4;padding:6px 16px;cursor:pointer;display:flex;align-items:center;gap:8px;flex-shrink:0;transition:.15s}
.history-bar:hover{background:#e4ecf5}
.history-bar .hb-icon{font-size:14px;color:#888;transition:transform .2s}
.history-bar .hb-icon.open{transform:rotate(90deg)}
.history-bar .hb-text{font-size:12px;color:#555;flex:1}
.history-bar .hb-badge{font-size:11px;background:#2d3e50;color:#fff;padding:1px 8px;border-radius:10px}
.msg.msg-hidden{display:none}
</style>
</head>
<body>

<!-- Context menu -->
<div class="context-menu" id="contextMenu">
    <div class="cm-item" data-action="rename">Rename</div>
    <div class="cm-item" data-action="pin" id="pinMenuItem">Pin to top</div>
    <div class="cm-item danger" data-action="delete">Delete</div>
</div>

<!-- Sidebar -->
<div class="sidebar" id="sidebar">
    <div class="sidebar-header">
        <span>Chat History</span>
        <button onclick="toggleSidebar()">&times;</button>
    </div>
    <div class="search-wrap">
        <input type="search" id="searchInput" placeholder="Search conversations...">
    </div>
    <div class="session-list" id="sessionList"></div>
    <div class="search-results" id="searchResults" style="display:none"></div>
</div>

<!-- Main -->
<div class="main">
    <div class="header">
        <div class="header-left">
            <button class="menu-btn" onclick="toggleSidebar()">&#9776;</button>
            <span class="header-title">Agent Assistant</span>
        </div>
        <span class="badge">Zero-Dep UI</span>
    </div>
    <div class="toolbar">
        <button class="clear-btn" id="clearCacheBtn">Clear Cache</button>
        <button class="new-btn" id="newSessionBtn">+ New Session</button>
    </div>
    <div class="chat-wrapper">
        <div class="chat-area" id="chatArea"></div>
        <div class="jump-rail" id="jumpRail"></div>
    </div>
    <div class="input-area">
        <input type="text" id="inputBox" placeholder="Enter your question..." autofocus>
        <button id="sendBtn">Send</button>
    </div>
</div>

<script>
const INITIAL_QUERY = {{INITIAL_QUERY_JSON}};
const SESSION_ID_FROM_SERVER = {{SESSION_ID_JSON}};
const MODE = {{MODE_JSON}};

// ---- DOM refs ----
const chatArea = document.getElementById('chatArea');
const inputBox = document.getElementById('inputBox');
const sendBtn = document.getElementById('sendBtn');
const clearBtn = document.getElementById('clearCacheBtn');
const newBtn = document.getElementById('newSessionBtn');
const sidebar = document.getElementById('sidebar');
const sessionList = document.getElementById('sessionList');
const jumpRail = document.getElementById('jumpRail');
const ctxMenu = document.getElementById('contextMenu');
const searchInput = document.getElementById('searchInput');
const searchResults = document.getElementById('searchResults');

let sessionId = localStorage.getItem('sessionId') || '';
let messagesCache = [];
let loadedSessionId = '';
let ctxSessionId = '';
let sessionMeta = {};   // sid -> {pinned, name}
let searchDebounceTimer = null;
let searchPendingSid = null;   // session to scroll to after messages load

function formatTime(isoStr) {
    if (!isoStr) return '';
    const d = new Date(isoStr);
    if (isNaN(d)) return '';
    const pad = n => String(n).padStart(2,'0');
    return pad(d.getHours())+':'+pad(d.getMinutes());
}

function formatDate(isoStr) {
    if (!isoStr) return '';
    return isoStr.slice(0,10);
}

// ===== Search =====
function escapeRegex(str) {
    return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function highlightMatchText(snippet, query) {
    const escaped = snippet.replace(/</g,'&lt;').replace(/>/g,'&gt;');
    const regex = new RegExp('(' + escapeRegex(query) + ')', 'gi');
    return escaped.replace(regex, '<mark>$1</mark>');
}

function doSearch() {
    const q = searchInput.value.trim();
    if (q.length < 2) {
        clearSearch();
        return;
    }
    clearTimeout(searchDebounceTimer);
    searchDebounceTimer = setTimeout(async () => {
        try {
            const r = await fetch('/api/search_sessions?q=' + encodeURIComponent(q));
            const d = await r.json();
            if (d.status === 'success') {
                renderSearchResults(d.results, q);
            }
        } catch(e) { console.warn(e); }
    }, 300);
}

function renderSearchResults(results, query) {
    searchResults.innerHTML = '';
    if (!results || results.length === 0) {
        searchResults.innerHTML = '<div class="search-no-results">No matching conversations</div>';
        searchResults.style.display = 'block';
        sessionList.style.display = 'none';
        return;
    }
    searchResults.style.display = 'block';
    sessionList.style.display = 'none';

    results.forEach(sr => {
        const group = document.createElement('div');
        group.className = 'search-result-group';
        if (sr.pinned) group.classList.add('pinned-sr');

        const header = document.createElement('div');
        header.className = 'search-result-header';
        header.innerHTML = '<span class="sr-name">' +
            (sr.pinned ? '<span class="sr-pin">&#128204;</span>' : '') +
            (sr.display_name || '(empty)').replace(/</g,'&lt;').replace(/>/g,'&gt;').slice(0,60) +
            '</span><span class="sr-badge">' + sr.msg_count + ' msgs</span>';
        header.addEventListener('click', () => switchSession(sr.session_id));
        group.appendChild(header);

        sr.matched_messages.forEach(mm => {
            const item = document.createElement('div');
            item.className = 'search-match-item';
            const roleTag = '<span class="sm-role">' + (mm.role === 'user' ? 'Q' : 'A') + '</span>';
            const snippetHtml = highlightMatchText(mm.snippet || '', query);
            item.innerHTML = roleTag + snippetHtml;
            item.addEventListener('click', () => {
                searchPendingSid = sr.session_id;
                switchSessionAndScroll(sr.session_id, mm.msg_index);
            });
            group.appendChild(item);
        });

        searchResults.appendChild(group);
    });
}

function clearSearch() {
    searchResults.style.display = 'none';
    searchResults.innerHTML = '';
    sessionList.style.display = '';
    searchPendingSid = null;
}

async function switchSessionAndScroll(newId, msgIdx) {
    if (newId === loadedSessionId) {
        scrollToMessage(msgIdx);
        flashMatchBubble(msgIdx);
        return;
    }
    // Save current history bar state before switching
    removeHistoryBar();
    try {
        const r = await fetch('/api/session_messages?session_id='+encodeURIComponent(newId));
        const d = await r.json();
        if (d.status !== 'success') return;
        sessionId = newId; loadedSessionId = newId;
        localStorage.setItem('sessionId', newId);
        clearMessages();
        const msgs = d.messages || [];
        if (msgs.length === 0) {
            appendMessage('assistant', 'Hello! I am your intelligent assistant. I can check weather, run code, retrieve documents, and more. How can I help you today?');
        } else {
            msgs.forEach(m => appendMessage(m.role, m.content, '', m.msg_index));
            // Restore this session's history bar if previously cleared
            restoreHistoryBar(newId);
        }
        refreshSessionList();
        // Scroll to the matched message after rendering
        setTimeout(() => {
            scrollToMessage(msgIdx);
            flashMatchBubble(msgIdx);
        }, 200);
    } catch(e) { console.warn(e); }
}

function flashMatchBubble(msgIdx) {
    const t = chatArea.querySelector('.msg[data-msg-idx="'+msgIdx+'"]');
    if (t) {
        const b = t.querySelector('.bubble');
        if (b) {
            b.style.transition = 'background .4s';
            b.style.boxShadow = '0 0 0 3px #f0a030';
            b.style.background = t.classList.contains('user') ? '#4a3a1a' : '#faf0d0';
            setTimeout(() => {
                b.style.boxShadow = '';
                b.style.background = '';
            }, 2000);
        }
    }
}

// ===== Copy to clipboard =====
async function copyText(text) {
    try { await navigator.clipboard.writeText(text); } catch(e) {
        const ta = document.createElement('textarea');
        ta.value = text; document.body.appendChild(ta); ta.select();
        document.execCommand('copy'); document.body.removeChild(ta);
    }
}

// ===== Messages =====
function appendMessage(role, content, ts, msgIdx) {
    const div = document.createElement('div');
    div.className = 'msg ' + role;
    // Use the server-side full_history index when available so search
    // results and jump dots stay aligned with the reloaded conversation.
    div.dataset.msgIdx = (msgIdx !== undefined && msgIdx !== null) ? msgIdx : messagesCache.length;

    const avatar = document.createElement('div');
    avatar.className = 'avatar';
    avatar.textContent = role === 'user' ? 'U' : 'A';

    const bubbleWrap = document.createElement('div');
    bubbleWrap.className = 'bubble-wrap';

    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    bubble.textContent = content;

    const footer = document.createElement('div');
    footer.style.display = 'flex'; footer.style.justifyContent = 'space-between'; footer.style.alignItems = 'center';

    const timeDiv = document.createElement('div');
    timeDiv.className = 'timestamp';
    timeDiv.textContent = ts || formatTime(new Date().toISOString());

    footer.appendChild(timeDiv);
    if (role === 'assistant') {
        const copyBtn = document.createElement('button');
        copyBtn.className = 'copy-btn';
        copyBtn.textContent = 'Copy';
        copyBtn.addEventListener('click', function(e) {
            e.stopPropagation();
            copyText(content);
            this.textContent = 'Copied!';
            setTimeout(() => { this.textContent = 'Copy'; }, 1500);
        });
        footer.appendChild(copyBtn);
    }

    bubble.appendChild(footer);
    bubbleWrap.appendChild(bubble);
    div.appendChild(avatar);
    div.appendChild(bubbleWrap);
    chatArea.appendChild(div);
    chatArea.scrollTop = chatArea.scrollHeight;

    messagesCache.push({role, content, ts: ts || formatTime(new Date().toISOString())});
    rebuildJumpDots();
}

function clearMessages() {
    chatArea.innerHTML = ''; messagesCache = []; jumpRail.innerHTML = '';
}

// ===== Quick-jump dots =====
function rebuildJumpDots() {
    jumpRail.innerHTML = '';
    // Build dots from the DOM so they always match the *visible* user questions.
    // Collapsed (msg-hidden) messages are skipped: fewer dots when collapsed,
    // all dots when expanded. Toggling the history bar re-runs this.
    const visibleUserMsgs = chatArea.querySelectorAll('.msg.user:not(.msg-hidden)');
    visibleUserMsgs.forEach(el => {
        const idx = parseInt(el.dataset.msgIdx, 10);
        if (isNaN(idx)) return;
        const wr = document.createElement('div');
        wr.className = 'jump-dot-wrapper';
        const dot = document.createElement('div');
        dot.className = 'jump-dot'; dot.dataset.idx = idx;
        dot.addEventListener('click', () => scrollToMessage(idx));
        const lb = document.createElement('div');
        lb.className = 'jump-label';
        const bubble = el.querySelector('.bubble');
        lb.textContent = (bubble ? bubble.textContent : '').slice(0,40);
        wr.appendChild(dot); wr.appendChild(lb); jumpRail.appendChild(wr);
    });
    highlightCurrentDot();
}

function highlightCurrentDot() {
    const dots = jumpRail.querySelectorAll('.jump-dot');
    dots.forEach(d => d.classList.remove('active-dot'));
    const userMsgs = chatArea.querySelectorAll('.msg.user:not(.msg-hidden)');
    let bestIdx = -1, bestDist = Infinity;
    const cr = chatArea.getBoundingClientRect();
    userMsgs.forEach(el => {
        const idx = parseInt(el.dataset.msgIdx);
        const r = el.getBoundingClientRect();
        const d = Math.abs(r.top - cr.top - 20);
        if (d < bestDist) { bestDist = d; bestIdx = idx; }
    });
    if (bestIdx >= 0) {
        const t = jumpRail.querySelector('.jump-dot[data-idx="'+bestIdx+'"]');
        if (t) t.classList.add('active-dot');
    }
}
chatArea.addEventListener('scroll', highlightCurrentDot);

function scrollToMessage(idx) {
    const t = chatArea.querySelector('.msg[data-msg-idx="'+idx+'"]');
    if (t) {
        t.scrollIntoView({behavior:'smooth',block:'start'});
        const b = t.querySelector('.bubble');
        if (b) { b.style.transition='background .3s';
            b.style.background=t.classList.contains('user')?'#3a5a7a':'#dce6f0';
            setTimeout(()=>b.style.background='',800); }
    }
}

// ===== Sidebar context menu =====
function showContextMenu(sid, btnEl) {
    ctxSessionId = sid;
    const rect = btnEl.getBoundingClientRect();
    ctxMenu.style.display = 'block';
    ctxMenu.style.left = Math.min(rect.left - 130, window.innerWidth - 160) + 'px';
    ctxMenu.style.top = rect.bottom + 4 + 'px';
    const pinItem = document.getElementById('pinMenuItem');
    if (sessionMeta[sid] && sessionMeta[sid].pinned) {
        pinItem.textContent = 'Unpin';
    } else {
        pinItem.textContent = 'Pin to top';
    }
}

function hideContextMenu() { ctxMenu.style.display = 'none'; }

document.addEventListener('click', function(e) {
    if (!ctxMenu.contains(e.target)) hideContextMenu();
});

ctxMenu.querySelectorAll('.cm-item').forEach(item => {
    item.addEventListener('click', async function() {
        const action = this.dataset.action;
        hideContextMenu();
        if (!ctxSessionId) return;
        if (action === 'rename') handleRename(ctxSessionId);
        else if (action === 'pin') handlePin(ctxSessionId);
        else if (action === 'delete') handleDelete(ctxSessionId);
    });
});

async function handleRename(sid) {
    const currentName = (sessionMeta[sid] && sessionMeta[sid].name) || '';
    const newName = prompt('Rename session:', currentName);
    if (newName === null) return;
    try {
        await fetch('/api/rename_session', {
            method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify({session_id: sid, name: newName.trim()})
        });
        await refreshSessionList();
    } catch(e) { console.warn(e); }
}

async function handlePin(sid) {
    try {
        await fetch('/api/pin_session', {
            method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify({session_id: sid})
        });
        await refreshSessionList();
    } catch(e) { console.warn(e); }
}

async function handleDelete(sid) {
    if (!confirm('Delete this conversation?')) return;
    try {
        const resp = await fetch('/api/delete_session', {
            method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify({session_id: sid})
        });
        const data = await resp.json();
        if (data.status === 'success') {
            if (sid === sessionId) {
                // Current session was deleted, create new one
                const nr = await fetch('/api/new_session', {method:'POST'});
                const nd = await nr.json();
                if (nd.session_id) {
                    sessionId = nd.session_id; loadedSessionId = nd.session_id;
                    localStorage.setItem('sessionId', nd.session_id);
                    clearMessages();
                    appendMessage('assistant', 'Hello! I am your intelligent assistant. I can check weather, run code, retrieve documents, and more. How can I help you today?');
                }
            }
            await refreshSessionList();
        }
    } catch(e) { console.warn(e); }
}

// ===== Sidebar =====
function toggleSidebar() { sidebar.classList.toggle('open'); }

async function refreshSessionList() {
    try {
        const r = await fetch('/api/sessions_list');
        const d = await r.json();
        if (d.status === 'success') {
            sessionMeta = d.meta || {};
            renderSessionList(d.sessions);
        }
    } catch(e) { console.warn(e); }
}

function renderSessionList(sessions) {
    sessionList.innerHTML = '';
    if (!sessions || sessions.length === 0) {
        sessionList.innerHTML = '<div class="session-list-empty">No conversations yet</div>';
        return;
    }
    // Sort: pinned first, then by updated_at
    const sorted = [...sessions].sort((a,b) => {
        const aPin = sessionMeta[a.id] && sessionMeta[a.id].pinned ? 1 : 0;
        const bPin = sessionMeta[b.id] && sessionMeta[b.id].pinned ? 1 : 0;
        if (aPin !== bPin) return bPin - aPin;
        return (b.updated_at||'').localeCompare(a.updated_at||'');
    });
    sorted.forEach(s => {
        const div = document.createElement('div');
        div.className = 'session-item';
        if (sessionMeta[s.id] && sessionMeta[s.id].pinned) div.classList.add('pinned');
        if (s.id === sessionId) div.classList.add('active');

        const displayName = (sessionMeta[s.id] && sessionMeta[s.id].name) || s.preview || '(empty)';
        const pinIcon = sessionMeta[s.id] && sessionMeta[s.id].pinned ? '  ' : '';
        const dateStr = s.updated_at ? s.updated_at.slice(0,16) : '';
        const info = document.createElement('div');
        info.className = 's-info';
        info.innerHTML = '<div>'+pinIcon+displayName.slice(0,50)+'</div><div class="s-date">'+dateStr+' &middot; '+s.msg_count+' msgs</div>';

        const menuBtn = document.createElement('button');
        menuBtn.className = 'session-menu-btn';
        menuBtn.textContent = '...';
        menuBtn.addEventListener('click', function(e) { e.stopPropagation(); showContextMenu(s.id, this); });

        div.appendChild(info);
        div.appendChild(menuBtn);
        div.addEventListener('click', function(e) {
            if (e.target.closest('.session-menu-btn')) return;
            switchSession(s.id);
        });
        sessionList.appendChild(div);
    });
}

async function switchSession(newId) {
    if (newId === loadedSessionId) return;
    // Save current history bar state before switching
    removeHistoryBar();
    try {
        const r = await fetch('/api/session_messages?session_id='+encodeURIComponent(newId));
        const d = await r.json();
        if (d.status !== 'success') return;
        sessionId = newId; loadedSessionId = newId;
        localStorage.setItem('sessionId', newId);
        clearMessages();
        const msgs = d.messages || [];
        if (msgs.length === 0) {
            appendMessage('assistant', 'Hello! I am your intelligent assistant. I can check weather, run code, retrieve documents, and more. How can I help you today?');
        } else {
            msgs.forEach(m => appendMessage(m.role, m.content, '', m.msg_index));
            // Restore this session's history bar if previously cleared
            restoreHistoryBar(newId);
        }
        refreshSessionList();
    } catch(e) { console.warn(e); }
}

// ===== Loading =====
function showLoading(show) {
    let el = document.getElementById('loadingIndicator');
    if (!el) {
        el = document.createElement('div');
        el.id = 'loadingIndicator'; el.className = 'loading';
        el.innerHTML = '<span>Thinking</span><span class="dot"></span><span class="dot"></span><span class="dot"></span>';
        chatArea.appendChild(el);
    }
    el.className = 'loading '+(show?'show':'');
    if (show) chatArea.scrollTop = chatArea.scrollHeight;
}

// ===== Send =====
async function sendMessage(text) {
    if (!text) { text = inputBox.value.trim(); if (!text) return; inputBox.value = ''; }
    else inputBox.value = '';
    searchInput.value = ''; clearSearch();
    appendMessage('user', text, formatTime(new Date().toISOString()));
    sendBtn.disabled = true; showLoading(true);
    try {
        const payload = {message: text};
        if (sessionId) payload.session_id = sessionId;
        const r = await fetch('/api/chat', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
        const d = await r.json();
        showLoading(false);
        if (d.session_id) {
            const changed = d.session_id !== sessionId;
            sessionId = d.session_id; localStorage.setItem('sessionId', sessionId);
            if (changed) { loadedSessionId = sessionId; refreshSessionList(); }
        }
        appendMessage('assistant', d.status==='ok' ? d.response : 'Error: '+d.error, d.timestamp ? formatTime(d.timestamp) : '');
        refreshSessionList();
    } catch(e) { showLoading(false); appendMessage('assistant', 'Network error: '+e.message, ''); }
    sendBtn.disabled = false; inputBox.focus();
}

// ===== Handlers =====
clearBtn.addEventListener('click', async function() {
    try {
        await fetch('/api/reset_round', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({session_id: sessionId})});
    } catch(e) {}
    // Hide all existing messages behind a collapsible history bar
    collapseMessagesToHistory();
});

// ---- Per-session history bar state (simple class-toggle approach) ----
// historyStateMap[sessionId] = { hiddenCount: N, expanded: boolean }
let historyStateMap = {};

function createHistoryBar(sid) {
    // Always remove any existing bar first -> only ONE history bar at a time
    removeHistoryBar();
    const state = historyStateMap[sid];
    if (!state || state.hiddenCount === 0) return;
    const msgs = chatArea.querySelectorAll('.msg');
    if (msgs.length === 0) return;
    const count = Math.min(state.hiddenCount, msgs.length);
    const isExpanded = state.expanded === true;

    // Apply visibility according to state
    for (let i = 0; i < count; i++) {
        msgs[i].classList.toggle('msg-hidden', !isExpanded);
    }

    const bar = document.createElement('div');
    bar.id = 'historyBar';
    bar.className = 'history-bar';
    bar.innerHTML = '<span class="hb-icon' + (isExpanded ? ' open' : '') + '">\u25B6</span><span class="hb-text">Previous conversation (' + count + ' messages)</span><span class="hb-badge">' + (isExpanded ? 'Collapse' : 'Expand') + '</span>';
    bar.addEventListener('click', function() {
        const st = historyStateMap[sid];
        if (!st) return;
        st.expanded = !st.expanded;
        const allMsgs = chatArea.querySelectorAll('.msg');
        const n = Math.min(st.hiddenCount, allMsgs.length);
        for (let i = 0; i < n; i++) {
            allMsgs[i].classList.toggle('msg-hidden', !st.expanded);
        }
        this.querySelector('.hb-icon').classList.toggle('open', st.expanded);
        this.querySelector('.hb-badge').textContent = st.expanded ? 'Collapse' : 'Expand';
        if (st.expanded) setTimeout(() => chatArea.scrollTop = chatArea.scrollHeight, 100);
        // Rebuild dots so they match the currently visible questions
        rebuildJumpDots();
    });

    const loadEl = document.getElementById('loadingIndicator');
    chatArea.insertBefore(bar, loadEl || chatArea.firstChild);
    rebuildJumpDots();
}

function collapseMessagesToHistory() {
    const existingMsgs = chatArea.querySelectorAll('.msg');
    if (existingMsgs.length === 0) return;
    historyStateMap[sessionId] = { hiddenCount: existingMsgs.length, expanded: false };
    createHistoryBar(sessionId);
}

function removeHistoryBar() {
    const bar = document.getElementById('historyBar');
    if (bar) bar.remove();
}

function restoreHistoryBar(sid) {
    const state = historyStateMap[sid];
    if (!state || state.hiddenCount === 0) return;
    createHistoryBar(sid);
}

function computeInitialTimeQuery() {
    const now = new Date();
    // Timezone label used in the default question. Change this if the target
    // timezone differs (e.g. 'New York Time', 'Tokyo Time', ...).
    const timezoneLabel = 'Beijing Time'; // UTC+8
    const beijingOffset = 8 * 60; // UTC+8 in minutes; adjust together with timezoneLabel
    const localOffset = now.getTimezoneOffset();
    const beijingTime = new Date(now.getTime() + (localOffset + beijingOffset) * 60 * 1000);
    const pad = n => String(n).padStart(2,'0');
    const timeStr = beijingTime.getFullYear() + '-' + pad(beijingTime.getMonth()+1) + '-' + pad(beijingTime.getDate())
        + ' ' + pad(beijingTime.getHours()) + ':' + pad(beijingTime.getMinutes()) + ':' + pad(beijingTime.getSeconds());
    return 'Current time: ' + timezoneLabel + ' ' + timeStr + '. Use this time as reference';
}

newBtn.addEventListener('click', async function() {
    try {
        const r = await fetch('/api/new_session', {method:'POST', headers:{'Content-Type':'application/json'}});
        const d = await r.json();
        if (d.session_id) {
            sessionId = d.session_id; loadedSessionId = d.session_id;
            localStorage.setItem('sessionId', d.session_id);
            removeHistoryBar();
            searchInput.value = ''; clearSearch();
            clearMessages();
            appendMessage('assistant', 'Hello! I am your intelligent assistant. I can check weather, run code, retrieve documents, and more. How can I help you today?');
            refreshSessionList();
            // Auto-send time query after welcome message
            const timeQuery = computeInitialTimeQuery();
            setTimeout(() => sendMessage(timeQuery), 400);
        }
    } catch(e) { console.warn(e); }
});

sendBtn.addEventListener('click', () => sendMessage());
inputBox.addEventListener('keydown', e => { if (e.key==='Enter') { e.preventDefault(); sendMessage(); } });

// Search input handler
searchInput.addEventListener('input', () => doSearch());
searchInput.addEventListener('keydown', e => {
    if (e.key === 'Escape') {
        searchInput.value = '';
        clearSearch();
    }
});

// ===== Init =====
window.addEventListener('load', async function() {
    await refreshSessionList();
    if (!sessionId) {
        sessionId = 'session_'+new Date().toISOString().replace(/[:.]/g,'').slice(0,15);
        localStorage.setItem('sessionId', sessionId);
    }
    try {
        const r = await fetch('/api/session_messages?session_id='+encodeURIComponent(sessionId));
        const d = await r.json();
        if (d.status==='success' && d.messages && d.messages.length>0) {
            loadedSessionId = sessionId; d.messages.forEach(m => appendMessage(m.role, m.content, '', m.msg_index));
            // Restore this session's history bar if previously cleared
            restoreHistoryBar(sessionId);
        } else {
            appendMessage('assistant', 'Hello! I am your intelligent assistant. I can check weather, run code, retrieve documents, and more. How can I help you today?');
            loadedSessionId = sessionId;
        }
    } catch(e) {
        appendMessage('assistant', 'Hello! I am your intelligent assistant. I can check weather, run code, retrieve documents, and more. How can I help you today?');
        loadedSessionId = sessionId;
    }
    console.log('Mode:', MODE, 'Session:', sessionId);
});
</script>
</body>
</html>
"""

# ============================================================
#  HTTP Handler
# ============================================================

class ChatHandler(BaseHTTPRequestHandler):

    DB_PATH = "sessions.db"

    # ---- Meta (pin/rename) helpers ----
    def _load_meta(self):
        if not os.path.exists(SESSION_META_FILE):
            return {}
        try:
            with open(SESSION_META_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _save_meta(self, meta):
        try:
            with open(SESSION_META_FILE, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    # ---- Session listing ----
    def _list_sessions(self):
        if not os.path.exists(self.DB_PATH):
            return [], {}
        meta = self._load_meta()
        try:
            with sqlite3.connect(self.DB_PATH) as conn:
                cur = conn.execute("SELECT session_id, updated_at, full_history FROM sessions ORDER BY updated_at DESC")
                rows = cur.fetchall()
        except Exception:
            return [], meta
        sessions = []
        for session_id, updated_at, full_blob in rows:
            preview = ""
            msg_count = 0
            try:
                full = pickle.loads(full_blob)
                if full:
                    visible = reconstruct_visible_messages(full)
                    for vm in visible:
                        if vm["role"] == "user":
                            preview = vm["content"][:80]
                            break
                    msg_count = len(visible)
            except Exception:
                pass
            sessions.append({
                "id": session_id,
                "updated_at": str(updated_at) if updated_at else "",
                "preview": preview,
                "msg_count": msg_count
            })
        return sessions, meta

    def _get_session_messages(self, session_id):
        if not os.path.exists(self.DB_PATH):
            return None
        try:
            with sqlite3.connect(self.DB_PATH) as conn:
                cur = conn.execute("SELECT full_history FROM sessions WHERE session_id = ?", (session_id,))
                row = cur.fetchone()
            if row is None:
                return None
            full = pickle.loads(row[0])
        except Exception:
            return None
        return reconstruct_visible_messages(full)

    def _handle_search_sessions(self):
        """Search all session messages for a query string."""
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        q = (params.get("q", [""])[0] or "").strip()
        if not q or len(q) < 2:
            self._send_json({"status": "error", "error": "Query must be at least 2 characters"})
            return
        q_lower = q.lower()
        meta = self._load_meta()
        results = []
        if not os.path.exists(self.DB_PATH):
            self._send_json({"status": "success", "results": []})
            return
        try:
            with sqlite3.connect(self.DB_PATH) as conn:
                cur = conn.execute("SELECT session_id, updated_at, full_history FROM sessions ORDER BY updated_at DESC")
                rows = cur.fetchall()
        except Exception:
            self._send_json({"status": "success", "results": []})
            return
        for session_id, updated_at, full_blob in rows:
            try:
                full = pickle.loads(full_blob)
            except Exception:
                continue
            if not full:
                continue
            # Collect matching messages
            matches = []
            for idx, msg in enumerate(full):
                role = msg.get("role", "")
                if role not in ("user", "assistant"):
                    continue
                content = msg.get("content", "")
                if not content:
                    continue
                if role == "user" and is_internal_user_prompt(content):
                    continue
                pos = content.lower().find(q_lower)
                # Skip matches that only fall inside a [STATUS: ...] marker
                # (pipeline artifacts, not real conversation text).
                marker_spans = [(m.start(), m.end()) for m in STATUS_MARKER_RE.finditer(content)]
                while pos != -1 and any(ms <= pos < me for ms, me in marker_spans):
                    pos = content.lower().find(q_lower, pos + 1)
                if pos == -1:
                    continue
                # Build snippet around the match
                start = max(0, pos - 40)
                end = min(len(content), pos + len(q) + 40)
                snippet = content[start:end]
                if start > 0:
                    snippet = "..." + snippet
                if end < len(content):
                    snippet = snippet + "..."
                snippet = strip_status_markers(snippet)
                matches.append({
                    "msg_index": idx,
                    "role": role,
                    "snippet": snippet,
                    "match_pos": pos - start + (3 if start > 0 else 0),
                })
                if len(matches) >= 3:
                    break
            if not matches:
                continue
            # Determine display name
            sm = meta.get(session_id, {})
            display_name = sm.get("name") or ""
            if not display_name:
                for msg in full:
                    if msg.get("role") == "user":
                        c = msg.get("content", "")
                        if c and not is_internal_user_prompt(c):
                            display_name = c[:60]
                            break
                if not display_name:
                    display_name = "(empty)"
            results.append({
                "session_id": session_id,
                "display_name": display_name,
                "msg_count": len(reconstruct_visible_messages(full)),
                "matched_messages": matches,
                "pinned": bool(sm.get("pinned", False)),
            })
            # Cap at 20 results
            if len(results) >= 20:
                break
        # Sort: pinned first
        pinned = [r for r in results if r["pinned"]]
        unpinned = [r for r in results if not r["pinned"]]
        results = pinned + unpinned
        self._send_json({"status": "success", "results": results})

    # ---- HTTP ----
    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-type", "text/html; charset=utf-8")
            self.end_headers()
            iq = json.dumps(INITIAL_QUERY, ensure_ascii=False)
            sj = json.dumps(SESSION_ID, ensure_ascii=False)
            mode = "fixed" if FIXED_MODE else ("empty" if EMPTY_MODE else "new")
            mj = json.dumps(mode, ensure_ascii=False)
            html = HTML_TEMPLATE.replace("{{INITIAL_QUERY_JSON}}", iq)
            html = html.replace("{{SESSION_ID_JSON}}", sj)
            html = html.replace("{{MODE_JSON}}", mj)
            self.wfile.write(html.encode("utf-8"))
        elif self.path.startswith("/api/search_sessions"):
            self._handle_search_sessions()
        elif self.path.startswith("/api/session_messages"):
            self._handle_session_messages()
        elif self.path == "/api/sessions_list":
            self._handle_sessions_list()
        else:
            self.send_error(404)

    def do_POST(self):
        parsed = self.path.split('?')[0]
        if parsed == "/api/chat": self._handle_chat()
        elif parsed == "/api/reset_round": self._handle_reset_round()
        elif parsed == "/api/new_session": self._handle_new_session()
        elif parsed == "/api/rename_session": self._handle_rename_session()
        elif parsed == "/api/pin_session": self._handle_pin_session()
        elif parsed == "/api/delete_session": self._handle_delete_session()
        else: self.send_error(404)

    def _handle_chat(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8")
        try:
            data = json.loads(body)
            msg = data.get("message", "").strip()
            sid = data.get("session_id", "")
            if not msg:
                self._send_json({"status": "error", "error": "Message cannot be empty"}); return
            session_id = manager.current_session_id if (FIXED_MODE or NEW_MODE) else (manager.get_or_create_session(sid) if sid else manager.get_or_create_session(None))
            response = asyncio.run(handle_user_message_async(session_id, msg))
            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self._send_json({"status": "ok", "response": response, "session_id": session_id, "timestamp": ts})
        except json.JSONDecodeError:
            self._send_json({"status": "error", "error": "Invalid JSON"})
        except Exception as e:
            import traceback; traceback.print_exc()
            self._send_json({"status": "error", "error": str(e)})

    def _handle_reset_round(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8")
        try:
            data = json.loads(body); sid = data.get("session_id", "")
            if not sid: self._send_json({"status": "error", "error": "Missing session_id"}); return
            ok = manager.reset_round(sid)
            self._send_json({"status": "success" if ok else "error", "message": "OK" if ok else "Not found"})
        except Exception as e:
            self._send_json({"status": "error", "message": str(e)})

    def _handle_new_session(self):
        new_id = manager.get_or_create_session(None)
        if FIXED_MODE or NEW_MODE: manager.current_session_id = new_id
        self._send_json({"status": "success", "session_id": new_id})

    def _handle_sessions_list(self):
        sessions, meta = self._list_sessions()
        self._send_json({"status": "success", "sessions": sessions, "meta": meta})

    def _handle_session_messages(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        sid = params.get("session_id", [None])[0]
        if not sid: self._send_json({"status": "error", "error": "Missing session_id"}); return
        msgs = self._get_session_messages(sid)
        if msgs is None: self._send_json({"status": "error", "error": "Session not found"}); return
        self._send_json({"status": "success", "messages": msgs})

    def _handle_rename_session(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8")
        try:
            data = json.loads(body); sid = data.get("session_id", ""); name = data.get("name", "")
            if not sid: self._send_json({"status": "error", "error": "Missing session_id"}); return
            meta = self._load_meta()
            if sid not in meta: meta[sid] = {}
            meta[sid]["name"] = name
            self._save_meta(meta)
            self._send_json({"status": "success"})
        except Exception as e:
            self._send_json({"status": "error", "message": str(e)})

    def _handle_pin_session(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8")
        try:
            data = json.loads(body); sid = data.get("session_id", "")
            if not sid: self._send_json({"status": "error", "error": "Missing session_id"}); return
            meta = self._load_meta()
            if sid not in meta: meta[sid] = {}
            meta[sid]["pinned"] = not meta[sid].get("pinned", False)
            self._save_meta(meta)
            self._send_json({"status": "success", "pinned": meta[sid]["pinned"]})
        except Exception as e:
            self._send_json({"status": "error", "message": str(e)})

    def _handle_delete_session(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8")
        try:
            data = json.loads(body); sid = data.get("session_id", "")
            if not sid: self._send_json({"status": "error", "error": "Missing session_id"}); return
            # Delete from DB
            with sqlite3.connect(self.DB_PATH) as conn:
                conn.execute("DELETE FROM sessions WHERE session_id = ?", (sid,))
            # Clean in-memory
            if sid in manager.sessions: del manager.sessions[sid]
            # Clean meta
            meta = self._load_meta()
            if sid in meta: del meta[sid]; self._save_meta(meta)
            self._send_json({"status": "success"})
        except Exception as e:
            self._send_json({"status": "error", "message": str(e)})

    def _send_json(self, data):
        self.send_response(200)
        self.send_header("Content-type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def log_message(self, format, *args):
        print(f"[HTTP] {format % args}")


# ============================================================
def main():
    init_db()
    if NEW_MODE:
        manager.current_session_id = manager.get_or_create_session(None)
    server = HTTPServer((HOST, PORT), ChatHandler)
    print(f"\nAgent Web UI started at: http://{HOST}:{PORT}")
    if INITIAL_QUERY: print(f"Initial query set: {INITIAL_QUERY}")
    print(f"Session mode: {'Fixed' if FIXED_MODE else 'New' if NEW_MODE else 'Empty (localStorage)'}")
    print(f"Max rounds: {MAX_ROUNDS if MAX_ROUNDS > 0 else 'Unlimited'}")
    print("Press Ctrl+C to stop\n")
    try: server.serve_forever()
    except KeyboardInterrupt: print("\nServer stopped")

if __name__ == "__main__":
    main()
