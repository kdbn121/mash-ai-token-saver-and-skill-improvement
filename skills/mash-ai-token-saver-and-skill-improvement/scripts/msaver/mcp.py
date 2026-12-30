"""A small MCP server over stdin and stdout, for apps that have no terminal. No packages needed."""
import json
import sys
from pathlib import Path

from . import __version__, brief, outline, shrink, store

S, N = {"type": "string"}, {"type": "integer"}
TOOLS = {
    "shrink": ("Make a long log, JSON, CSV, diff or search result small. Problems stay, the full text is kept and gets a key.",
               {"text": S}, ["text"]),
    "get_full": ("Lines or matches from a text that was made small.", {"key": S, "lines": {**S, "description": "like 1-80"}, "grep": S}, ["key"]),
    "file_map": ("Names and line numbers of one code or Markdown file. With name: only that part.", {"path": S, "name": S}, ["path"]),
    "note_add": ("Save a decision, fix, fact, warning or todo for later chats.",
                 {"title": S, "text": S, "kind": {"type": "string", "enum": list(store.NOTE_KINDS)}, "project": S, "replaces": N}, ["title"]),
    "note_find": ("Search saved notes. Gives one line each; read the right one with note_show.", {"query": S, "project": S}, ["query"]),
    "note_show": ("One note in full.", {"id": N}, ["id"]),
    "lesson_add": ("Remember that a skill went wrong: what happened and what should happen. who=user for a correction by the user.",
                   {"skill": S, "saw": S, "want": S, "who": {"type": "string", "enum": ["user", "self"]}}, ["skill", "saw", "want"]),
    "lesson_list": ("Open lessons, and which have enough proof for a change.", {}, []),
    "brief": ("Short start of a new chat: plan, newest notes, ready lessons.", {"folder": S}, []),
}


def call(name, a):
    if name == "shrink":
        return shrink.shrink(a["text"], how="tool get_full, key")[0]
    if name == "get_full":
        return pick(store.get_full(a["key"]), a.get("lines"), a.get("grep"))
    if name == "file_map":
        text = Path(a["path"]).expanduser().read_text(encoding="utf-8", errors="replace")
        r = outline.show(a["path"], text, a["name"]) if a.get("name") else outline.outline(a["path"], text)
        return r or "Nothing found. Read the file itself."
    if name == "note_add":
        return "note %d %s" % store.note_add(a["title"], a.get("text", ""), a.get("kind", "fact"), a.get("project"), None, a.get("replaces"))
    if name == "note_find":
        return "\n".join(map(store.note_line, store.note_find(a["query"], a.get("project")))) or "No note fits."
    if name == "note_show":
        return "\n\n".join(store.note_full(r) for r in store.notes() if r["id"] == a["id"]) or "No such note."
    if name == "lesson_add":
        r, word = store.lesson_add(a["skill"], a["saw"], a["want"], a.get("who", "self"))
        return word + ": " + store.lesson_line(r)
    if name == "lesson_list":
        return "\n".join(store.lesson_line(r) for r in store.read_rows("lessons.jsonl") if r["state"] == "open") or "No open lessons."
    if name == "brief":
        return brief.brief(a.get("folder") or ".") or "Nothing saved yet."
    raise ValueError("no tool " + name)


def pick(text, lines=None, grep=None, limit=200):
    rows = list(enumerate(text.replace("\r\n", "\n").split("\n"), 1))
    if grep:
        rows = [r for r in rows if grep.lower() in r[1].lower()]
    if lines:
        a, _, b = str(lines).partition("-")
        rows = [r for r in rows if int(a) <= r[0] <= int(b or a)]
    out = ["%d\t%s" % r for r in rows[:limit]]
    if len(rows) > limit:
        out.append("[%d more lines. Use --lines or --grep]" % (len(rows) - limit))
    return "\n".join(out) or "Nothing there."


def serve():
    for raw in sys.stdin.buffer:
        try:
            m = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(m, dict) or "id" not in m:
            continue  # notifications need no answer
        method, p = m.get("method"), m.get("params") or {}
        reply = {"jsonrpc": "2.0", "id": m["id"]}
        if method == "initialize":
            reply["result"] = {"protocolVersion": p.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                               "serverInfo": {"name": "mash-ai-token-saver", "version": __version__}}
        elif method == "ping":
            reply["result"] = {}
        elif method == "tools/list":
            reply["result"] = {"tools": [{"name": n, "description": d, "inputSchema": {"type": "object", "properties": s, "required": r}}
                                         for n, (d, s, r) in TOOLS.items()]}
        elif method == "tools/call":
            try:
                text, bad = call(p.get("name"), p.get("arguments") or {}), False
            except (Exception, SystemExit) as e:
                text, bad = "%s: %s" % (type(e).__name__, e), True
            reply["result"] = {"content": [{"type": "text", "text": text}], "isError": bad}
        else:
            reply["error"] = {"code": -32601, "message": "unknown method"}
        sys.stdout.buffer.write((json.dumps(reply, ensure_ascii=False) + "\n").encode())
        sys.stdout.buffer.flush()
