#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
read_session.py - Read and export session data stored in SQLite (a single file contains both full_history and compressed_history)

Usage:
    python read_session.py [session_id | list]

    - No arguments: export all sessions, generating one file per session (containing both histories)
    - session_id: export the specified session
    - list: only update the session list file
    In all cases, session_list.txt is updated.
"""

import sqlite3
import pickle
import sys
import os

DB_PATH = "sessions.db"
EXPORT_DIR = "./Data/session"

def ensure_dir():
    os.makedirs(EXPORT_DIR, exist_ok=True)

def get_all_sessions():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.execute("SELECT session_id, updated_at, full_history, compressed_history FROM sessions ORDER BY updated_at DESC")
    rows = cursor.fetchall()
    conn.close()
    return rows

def get_session_by_id(session_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.execute("SELECT updated_at, full_history, compressed_history FROM sessions WHERE session_id = ?", (session_id,))
    row = cursor.fetchone()
    conn.close()
    return row

def export_session_to_file(session_id, updated_at, full_blob, comp_blob):
    """Export a session to a single file; the file name is sorted by time: YYYY-MM-DD_HH-MM-SS_session_id.txt (colons replaced with dashes)"""
    import json  # 导入 json 用于格式化输出

    try:
        full_data = pickle.loads(full_blob)
    except Exception as e:
        print(f"⚠️ Failed to parse full_history: {e}")
        full_data = None
    try:
        comp_data = pickle.loads(comp_blob)
    except Exception as e:
        print(f"⚠️ Failed to parse compressed_history: {e}")
        comp_data = None

    if full_data is None and comp_data is None:
        print(f"⚠️ Session {session_id} data is fully corrupted, skipping export")
        return

    time_part = updated_at.split('.')[0]
    time_part = time_part.replace(' ', '_')
    time_part = time_part.replace(':', '-')
    filename = f"{time_part}_{session_id}.txt"
    file_path = os.path.join(EXPORT_DIR, filename)

    def write_message_list(f, messages, title):
        f.write(f"[{title}]\n")
        f.write("-" * 80 + "\n")
        if messages is None:
            f.write("(Data corrupted, unable to parse)\n")
            return
        f.write(f"Total messages: {len(messages)}\n\n")
        for idx, msg in enumerate(messages, 1):
            role = msg.get("role", "unknown")
            f.write(f"[{idx}] role: {role}\n")
            
            # 打印 content（如果有）
            content = msg.get("content")
            if content is not None:
                f.write(f"content: {content}\n")
            
            # 打印 tool_calls（如果有）
            tool_calls = msg.get("tool_calls")
            if tool_calls:
                f.write(f"tool_calls:\n")
                f.write(json.dumps(tool_calls, indent=2, ensure_ascii=False))
                f.write("\n")
            
            # 如果是 tool 消息，打印 tool_call_id
            if role == "tool":
                tool_call_id = msg.get("tool_call_id")
                if tool_call_id:
                    f.write(f"tool_call_id: {tool_call_id}\n")
            
            f.write("-" * 80 + "\n")

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(f"{'='*20} Session ID: {session_id} {'='*20}\n")
        f.write(f"Last updated: {updated_at}\n\n")
        write_message_list(f, full_data, "Full History (full_history)")
        f.write("\n\n")
        write_message_list(f, comp_data, "Compressed History (compressed_history)")

    print(f"✅ Exported: {file_path}")

def export_all_sessions():
    rows = get_all_sessions()
    if not rows:
        print("⚠️ No sessions found")
        return
    for session_id, updated_at, full_blob, comp_blob in rows:
        export_session_to_file(session_id, updated_at, full_blob, comp_blob)

def update_list_file():
    rows = get_all_sessions()
    if not rows:
        list_content = "(No session records)\n"
    else:
        lines = []
        for session_id, updated_at, full_blob, comp_blob in rows:
            # Statistics
            try:
                full_data = pickle.loads(full_blob)
                full_cnt = len(full_data)
            except:
                full_cnt = "parse failed"
            try:
                comp_data = pickle.loads(comp_blob)
                comp_cnt = len(comp_data)
            except:
                comp_cnt = "parse failed"
            size_full = len(full_blob)
            size_comp = len(comp_blob)
            lines.append(f"{session_id} | {updated_at} | full: {size_full} bytes ({full_cnt} msgs) / comp: {size_comp} bytes ({comp_cnt} msgs)")
        list_content = "\n".join(lines) + "\n"

    file_path = os.path.join(EXPORT_DIR, "session_list.txt")
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(list_content)
    print(f"📋 Updated session list: {file_path}")

def main():
    ensure_dir()

    if len(sys.argv) == 1:
        export_all_sessions()
        update_list_file()
        return

    arg = sys.argv[1].strip()
    if arg.lower() == "list":
        update_list_file()
        return

    session_info = get_session_by_id(arg)
    if session_info is None:
        print(f"⚠️ Session not found: {arg}")
        update_list_file()
        return

    updated_at, full_blob, comp_blob = session_info
    export_session_to_file(arg, updated_at, full_blob, comp_blob)
    update_list_file()

if __name__ == "__main__":
    main()
