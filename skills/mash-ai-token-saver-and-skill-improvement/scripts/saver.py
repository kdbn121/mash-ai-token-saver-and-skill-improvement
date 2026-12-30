#!/usr/bin/env python3
"""MASH AI Token Saver and Skill Improvement. Python 3.9 or newer, nothing to install.

  run -- COMMAND            run it, show a small result, keep the full one
  shrink [FILE]             make a file or piped text small
  get KEY                   back to the full text (--lines 1-80, --grep WORD)
  outline FILE [NAME]       map of a file, or one function of it
  note add|find|show|list|forget
  plan new|now|done         PLAN.md, one phase at a time
  brief                     short start of a new chat
  lesson add|list|close     what went wrong with a skill, with proof
  improve start|diff|apply|undo|drop|list
  check FOLDER              look for faults in a skill
  setup scan|cost           what a project needs, what skills cost
  model set|pick|out|list   cheapest model that can do the job
  stats, doctor, mcp
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True

from msaver import __version__, brief, hook, improve, mcp, outline, plan, setup, shrink, store  # noqa: E402

GET = '%s "%s" get' % ("python" if os.name == "nt" else "python3", os.path.abspath(__file__))


def cmd_run(a):
    cmd = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not cmd:
        raise SystemExit("What should run? run -- npm test")
    one = len(cmd) == 1 and any(c in cmd[0] for c in " |&;<>")
    try:
        r = subprocess.run(cmd[0] if one else [shutil.which(cmd[0]) or cmd[0], *cmd[1:]], shell=one,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as e:
        print("Cannot run %s: %s" % (cmd[0], e))
        return 127
    text = r.stdout.decode("utf-8", "replace")
    small = shrink.shrink(text, a.kind, a.room, GET)[0]
    print(small.rstrip("\n") or "(no output)")
    if r.returncode:
        print("[exit code %d]" % r.returncode)
    return r.returncode if r.returncode >= 0 else 128 - r.returncode


def cmd_shrink(a):
    raw = Path(a.file).read_bytes() if a.file != "-" else sys.stdin.buffer.read()
    ext = Path(a.file).suffix.lower()
    if a.kind == "auto" and (ext in outline.KIND or ext in (".py", ".html", ".yaml", ".yml", ".toml")):
        a.kind = "code"  # a file somebody wrote is never cut, use outline for it
    text, kind, before, after, key = shrink.shrink(raw.decode("utf-8", "replace"), a.kind, a.room, GET)
    print(text)
    if not key:
        print("[saver: %s, nothing to gain, shown as it is]" % kind, file=sys.stderr)


def cmd_get(a):
    text = store.get_full(a.key)
    if a.all:
        out = text
    else:
        out = mcp.pick(text, a.lines, a.grep)
    print(out)
    store.log_saving("get", 0, store.tokens(out))


def cmd_outline(a):
    text = Path(a.file).read_text(encoding="utf-8", errors="replace")
    out = outline.show(a.file, text, a.name) if a.name else outline.outline(a.file, text)
    if not out:
        print("No part called %s in %s." % (a.name, a.file) if a.name else "No map for this kind of file. Read it with a line range.")
        return 1
    print(out)


def cmd_note(a):
    where = None if a.everywhere else a.project or store.project()
    if a.do == "add":
        text = sys.stdin.read() if a.text == "-" else a.text or ""
        print("note %d %s" % store.note_add(" ".join(a.words), text, a.kind, a.project, a.files, a.replaces))
    elif a.do == "find":
        rows = store.note_find(" ".join(a.words), where)
        print("\n".join(map(store.note_line, rows)) or "No note fits. Try other words, or --everywhere.")
    elif a.do == "list":
        rows = [r for r in store.notes(where) if a.everywhere or not r.get("old")]
        print("\n".join(map(store.note_line, rows[-30:])) or "No notes yet.")
    else:
        ids = {int(w) for w in a.words if w.isdigit()}
        if not ids:
            raise SystemExit("Give the number of the note.")
        if a.do == "show":
            print("\n\n".join(store.note_full(r) for r in store.notes() if r["id"] in ids) or "No such note.")
        else:
            print("%d notes deleted" % store.note_forget(ids))


def cmd_plan(a):
    if a.do == "new":
        print("made", plan.new())
        return
    p = plan.find()
    if not p:
        raise SystemExit("No PLAN.md here. Make one: plan new")
    if a.do == "done":
        print("done:", plan.done(p, a.note))
    print(plan.now(p, facts=a.do == "now"))


def cmd_lesson(a):
    if a.do == "add":
        if not a.skill:
            raise SystemExit("Which skill? --skill NAME, or --skill new:NAME for one that does not exist yet.")
        r, word = store.lesson_add(a.skill, a.saw or "", a.want or "", a.who, a.proof or "")
        print(word + ":", store.lesson_line(r))
    elif a.do == "list":
        rows = [r for r in store.read_rows("lessons.jsonl") if (a.everything or r["state"] == "open") and a.skill in (None, r["skill"])]
        for r in sorted(rows, key=lambda r: (not store.lesson_ready(r), r["skill"])):
            print(store.lesson_line(r))
        if not rows:
            print("No open lessons.")
    else:
        print("%d lessons closed" % store.lesson_close({int(i) for i in a.ids}, "dropped" if a.drop else "done"))


def show_check(folder):
    bad, warn = improve.check(folder)
    for b in bad:
        print("FAULT  " + b)
    for w in warn:
        print("hint   " + w)
    if not bad:
        print("ok     no faults")
    return 1 if bad else 0


def cmd_improve(a):
    if a.do == "list":
        print("\n".join(improve.staged()) or "Nothing is staged.")
        return
    if not a.target:
        raise SystemExit("Which skill?")
    if a.do == "start":
        name, copy = improve.start(a.target)
        print("Edit this copy, the real skill is untouched:\n%s" % copy)
        for r in store.read_rows("lessons.jsonl"):
            if r["state"] == "open" and r["skill"].split(":")[-1] == name:
                print(store.lesson_line(r))
        show_check(copy)
    elif a.do == "diff":
        print(improve.diff(a.target) or "No difference yet.")
        return show_check(improve.info(a.target)[0])
    elif a.do == "apply":
        if not a.yes:
            print(improve.diff(a.target) or "No difference yet.")
            print("Show this to the user. After a clear yes: improve apply %s --yes" % a.target)
            return 2
        live, back = improve.apply(a.target, [int(i) for i in a.lessons.split(",") if i.strip()])
        print("changed %s\nbackup  %s\nback again: improve undo %s" % (live, back, a.target))
    elif a.do == "undo":
        print("as before: %s" % improve.undo(a.target))
    else:
        improve.drop(a.target)
        print("copy dropped, the skill was never touched")


def cmd_model(a):
    rows = store.ladder()
    if a.do == "set":
        new = []
        for part in ",".join(a.args).split(","):
            name, _, level = part.strip().rpartition(":")
            if not name or level not in store.LEVELS:
                raise SystemExit("Like this: model set haiku:light,sonnet:middle,opus:strong")
            new.append({"name": name, "level": level})
        store.ladder_save(new)
        rows = new
    elif a.do == "out":
        hit = [r for r in rows if a.args and r["name"].lower() == a.args[0].lower()]
        if not hit:
            raise SystemExit("Not on the list. See: model list")
        hit[0]["out_until"] = int(time.time() + a.hours * 3600)
        store.ladder_save(rows)
    elif a.do == "pick":
        need = a.args[0] if a.args else "middle"
        if need not in store.LEVELS:
            raise SystemExit("light, middle or strong?")
        r, fits = store.ladder_pick(need)
        if not r:
            print("Nothing is free. " + ("See: model list" if rows else "First: model set NAME:light,NAME:middle,NAME:strong"))
            return 1
        print(r["name"] + ("" if fits else "  (weaker than needed, tell the user)"))
        return
    for r in rows:
        left = r.get("out_until", 0) - time.time()
        print("%-7s %s%s" % (r["level"], r["name"], "  used up, back in %.1f h" % (left / 3600) if left > 0 else ""))
    if not rows:
        print("Empty. model set haiku:light,sonnet:middle,opus:strong")


def cmd_stats(a):
    rows = [r for r in store.read_rows("savings.jsonl") if r["t"] > time.time() - a.days * 86400]
    kinds = {}
    for r in rows:
        k = kinds.setdefault(r["kind"], [0, 0, 0])
        k[0] += 1
        k[1] += r["before"]
        k[2] += r["after"]
    before, after = (sum(k[i] for k in kinds.values()) for i in (1, 2))
    print("Last %d days, estimated tokens" % a.days)
    for name, (n, b, c) in sorted(kinds.items(), key=lambda x: -x[1][1]):
        print("  %-7s %4dx  %9s -> %8s" % (name, n, format(b, ","), format(c, ",")))
    if before:
        print("  saved %s (%d%%), looking things up again already taken off" % (format(before - after, ","), round(100 * (before - after) / before)))
    else:
        print("  nothing measured yet")


def cmd_doctor(_):
    ok = sys.version_info >= (3, 9)
    print("%s  Python %d.%d" % ("ok " if ok else "BAD", *sys.version_info[:2]))
    try:
        p = store.home() / ".try"
        p.write_text("x")
        p.unlink()
        print("ok   can write to %s" % store.home())
    except OSError as e:
        ok = False
        print("BAD  cannot write to %s: %s. Set MASH_SAVER_HOME to another folder" % (store.home(), e))
    text = "\n".join("12:00:%02d INFO item %d ok" % (i % 60, i) for i in range(400)) + "\n12:09:00 ERROR disk full\n" + \
        "\n".join("12:10:%02d INFO item %d ok" % (i % 60, i) for i in range(400))
    small, _, b, c, key = shrink.shrink(text, note=False)
    good = key and "ERROR disk full" in small and store.get_full(key) == text
    ok = ok and bool(good)
    print("%s  shrink: %d -> %d tokens, the error stayed, the full text came back" % ("ok " if good else "BAD", b, c))
    print("version %s" % __version__)
    return 0 if ok else 1


def main(argv=None):
    for s in (sys.stdout, sys.stderr, sys.stdin):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="saver.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="")

    def new(name, fn):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        return p
    for name, fn in (("run", cmd_run), ("shrink", cmd_shrink)):
        p = new(name, fn)
        p.add_argument("--kind", default="auto", choices=["auto", "code", *shrink.KINDS])
        p.add_argument("--room", type=int, default=1200, help="about how many tokens the result may have")
        if name == "run":
            p.add_argument("command", nargs=argparse.REMAINDER)
        else:
            p.add_argument("file", nargs="?", default="-")
    p = new("get", cmd_get)
    p.add_argument("key")
    p.add_argument("--lines")
    p.add_argument("--grep")
    p.add_argument("--all", action="store_true")
    p = new("outline", cmd_outline)
    p.add_argument("file")
    p.add_argument("name", nargs="?")
    p = new("note", cmd_note)
    p.add_argument("do", choices=["add", "find", "show", "list", "forget"])
    p.add_argument("words", nargs="*")
    p.add_argument("--text", help="- reads it from the pipe")
    p.add_argument("--kind", default="fact", choices=store.NOTE_KINDS)
    p.add_argument("--files", nargs="*", default=[])
    p.add_argument("--replaces", type=int)
    p.add_argument("--project")
    p.add_argument("--everywhere", action="store_true")
    p = new("plan", cmd_plan)
    p.add_argument("do", choices=["new", "now", "done"])
    p.add_argument("note", nargs="?", default="")
    p = new("brief", lambda a: print(brief.brief() or "Nothing saved yet."))
    p = new("lesson", cmd_lesson)
    p.add_argument("do", choices=["add", "list", "close"])
    p.add_argument("ids", nargs="*")
    p.add_argument("--skill")
    p.add_argument("--saw")
    p.add_argument("--want")
    p.add_argument("--proof")
    p.add_argument("--who", default="self", choices=["self", "user"])
    p.add_argument("--drop", action="store_true")
    p.add_argument("--everything", action="store_true")
    p = new("improve", cmd_improve)
    p.add_argument("do", choices=["start", "diff", "apply", "undo", "drop", "list"])
    p.add_argument("target", nargs="?")
    p.add_argument("--yes", action="store_true")
    p.add_argument("--lessons", default="")
    p = new("check", lambda a: show_check(a.folder))
    p.add_argument("folder")
    p = new("setup", lambda a: print(setup.scan(a.folder) if a.do == "scan" else setup.cost(a.inside)))
    p.add_argument("do", choices=["scan", "cost"])
    p.add_argument("folder", nargs="?", default=".")
    p.add_argument("--in", dest="inside", nargs="*", default=[])
    p = new("model", cmd_model)
    p.add_argument("do", choices=["set", "pick", "out", "list"])
    p.add_argument("args", nargs="*")
    p.add_argument("--hours", type=float, default=5)
    p = new("stats", cmd_stats)
    p.add_argument("--days", type=int, default=7)
    new("doctor", cmd_doctor)
    new("mcp", lambda a: mcp.serve())
    p = new("hook", lambda a: hook.run(a.event))
    p.add_argument("event", choices=["start", "after"])
    a = ap.parse_args(argv)
    return a.fn(a) or 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        os._exit(0)
    except (FileNotFoundError, PermissionError, IsADirectoryError) as e:
        sys.exit("%s: %s" % (e.strerror, e.filename))
