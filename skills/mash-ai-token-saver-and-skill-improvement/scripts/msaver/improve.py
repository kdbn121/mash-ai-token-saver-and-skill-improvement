"""Change a skill safely: copy, edit the copy, show the difference, swap only after a yes, undo at any time."""
import ast
import difflib
import hashlib
import json
import os
import re
import shutil
import time
from pathlib import Path

from . import store

TEXT = {".md", ".txt", ".py", ".js", ".mjs", ".ts", ".json", ".sh", ".yaml", ".yml", ".toml", ".html", ".css", ".csv"}


def files_of(folder):
    folder = Path(folder)
    return sorted(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts and ".git" not in p.parts)


def print_of(folder):
    h = hashlib.sha256()
    for p in files_of(folder):
        h.update(p.relative_to(folder).as_posix().encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def front(text):
    """Frontmatter as a small dict, without a YAML library."""
    m = re.match(r"---\r?\n(.*?)\r?\n---\s*(\n|\Z)", text.lstrip("\ufeff"), re.S)
    if not m:
        return None, text
    out, key = {}, None
    for line in m.group(1).splitlines():
        k = re.match(r"([A-Za-z][\w-]*):\s*(.*)$", line)
        if k:
            key = k.group(1)
            out[key] = "" if k.group(2) in (">", "|", ">-", "|-") else k.group(2).strip()
        elif key and line.strip():
            out[key] = (out[key] + " " + line.strip()).strip()
    for k, v in out.items():
        if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'":
            out[k] = v[1:-1]
    return out, text[m.end():]


def check(folder):
    """(errors, warnings) for a skill folder."""
    folder = Path(folder)
    bad, warn = [], []
    main = folder / "SKILL.md"
    if not main.is_file():
        return ["SKILL.md is missing"], []
    text = main.read_text(encoding="utf-8", errors="replace")
    meta, body = front(text)
    if meta is None:
        return ["SKILL.md does not start with a --- block (name, description)"], []
    name, desc = meta.get("name", ""), meta.get("description", "")
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 64:
        bad.append("name must be small letters, numbers and single hyphens, at most 64: %r" % name)
    elif name != folder.name and "staged" not in folder.parts:
        warn.append("folder is called %s, the skill %s" % (folder.name, name))
    if not desc:
        bad.append("description is empty, no agent will ever pick this skill")
    if len(desc) > 1024:
        bad.append("description has %d characters, the limit is 1024" % len(desc))
    if "<" in desc or ">" in desc:
        bad.append("description has < or >, some apps refuse that")
    if desc and not re.search(r"(?i)\b(use|when|for)\b", desc):
        warn.append("description does not say when to use the skill")
    size = store.tokens(body)
    if size > 5000:
        warn.append("SKILL.md costs about %d tokens at every use. Move details to references/" % size)
    for ref in sorted(set(re.findall(r"`((?:references|scripts|assets|templates)/[\w./-]+\.\w+)", body) +
                          re.findall(r"\]\(((?!https?:|#|mailto:)[\w./-]+\.\w+)\)", body))):
        if not (folder / ref).exists():
            bad.append("SKILL.md points to %s, which is not there" % ref)
    seen = {}
    for i, line in enumerate(body.splitlines(), 1):
        k = " ".join(store.words(line))
        if len(k) > 60:
            if k in seen:
                warn.append("the same line twice in the text: %d and %d" % (seen[k], i))
            seen[k] = i
    for p in files_of(folder):
        rel = p.relative_to(folder).as_posix()
        if p.suffix == ".py":
            try:
                ast.parse(p.read_text(encoding="utf-8", errors="replace"))
            except SyntaxError as e:
                bad.append("%s does not run: line %s, %s" % (rel, e.lineno, e.msg))
        elif p.suffix == ".json":
            try:
                json.loads(p.read_text(encoding="utf-8-sig"))
            except ValueError as e:
                bad.append("%s is not valid JSON: %s" % (rel, e))
        if p.suffix in TEXT and p.stat().st_size < 400000:
            t = p.read_text(encoding="utf-8", errors="replace")
            for pattern, _ in store.SECRETS[:7]:
                if pattern.search(t):
                    bad.append("%s holds something that looks like a real key" % rel)
                    break
    return bad, warn


def slot(name):
    if not re.fullmatch(r"[\w.-]+", name) or name.startswith("."):
        raise SystemExit("Not a skill name: %r" % name)
    p = store.home() / "staged"
    p.mkdir(exist_ok=True)
    return p / name, p / (name + ".json")


def info(name):
    copy, note = slot(name)
    if not copy.is_dir() or not note.is_file():
        raise SystemExit("Nothing is staged for %s. First: improve start FOLDER" % name)
    return copy, json.loads(note.read_text(encoding="utf-8"))


def start(folder):
    live = Path(folder).expanduser().resolve()
    if not (live / "SKILL.md").is_file():
        raise SystemExit("No SKILL.md in %s" % live)
    copy, note = slot(live.name)
    if copy.exists():
        raise SystemExit("There is already a copy: %s\nUse it, or drop it: improve drop %s" % (copy, live.name))
    shutil.copytree(live, copy, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", ".git"))
    store.write_text(note, json.dumps({"live": str(live), "print": print_of(live), "t": int(time.time())}))
    return live.name, copy


def diff(name):
    copy, meta = info(name)
    live = Path(meta["live"])
    a = {p.relative_to(live).as_posix(): p for p in files_of(live)} if live.is_dir() else {}
    b = {p.relative_to(copy).as_posix(): p for p in files_of(copy)}
    out = []
    for rel in sorted(set(a) | set(b)):
        x = a[rel].read_bytes() if rel in a else b""
        y = b[rel].read_bytes() if rel in b else b""
        if x == y and rel in a and rel in b:
            continue
        try:
            out += difflib.unified_diff(x.decode().splitlines(), y.decode().splitlines(),
                                        rel if rel in a else "(new)", rel if rel in b else "(gone)", lineterm="", n=1)
        except UnicodeDecodeError:
            out.append("changed file, not text: " + rel)
    if out:
        old = store.tokens((live / "SKILL.md").read_text(encoding="utf-8")) if (live / "SKILL.md").is_file() else 0
        new = store.tokens((copy / "SKILL.md").read_text(encoding="utf-8")) if (copy / "SKILL.md").is_file() else 0
        out.append("[SKILL.md: about %d -> %d tokens]" % (old, new))
    return "\n".join(out)


def swap(live, source):
    """Put source in the place of live. If anything fails, live is as before."""
    new = live.with_name(".%s.new-%d" % (live.name, os.getpid()))
    old = live.with_name(".%s.old-%d" % (live.name, os.getpid()))
    shutil.copytree(source, new, symlinks=True)
    try:
        os.replace(live, old)
        try:
            os.replace(new, live)
        except OSError:
            os.replace(old, live)
            raise
    finally:
        shutil.rmtree(new, ignore_errors=True)
    shutil.rmtree(old, ignore_errors=True)


def apply(name, lessons=()):
    copy, meta = info(name)
    live = Path(meta["live"])
    if live.is_symlink() or not live.is_dir():
        raise SystemExit("The skill is not at %s any more." % live)
    if print_of(live) != meta["print"]:
        raise SystemExit("The skill changed since the copy was made. Nothing was touched.\nLook: improve diff %s. Then drop the copy and start again." % name)
    bad, _ = check(copy)
    if bad:
        raise SystemExit("Not applied, the copy has faults:\n- " + "\n- ".join(bad))
    if print_of(copy) == meta["print"]:
        raise SystemExit("The copy is the same as the skill, there is nothing to apply.")
    back = store.home() / "backups" / name / time.strftime("%Y%m%d-%H%M%S")
    n = 1
    while back.exists():
        back = back.with_name(back.name.split("_")[0] + "_%d" % n)
        n += 1
    shutil.copytree(live, back, symlinks=True)
    store.write_text(back.parent / "live.json", json.dumps({"live": str(live)}))
    try:
        swap(live, copy)
    except OSError as e:
        raise SystemExit("This folder cannot be changed from here (%s).\nThe finished copy is in %s. Upload that one instead." % (e, copy))
    if lessons:
        store.lesson_close(set(lessons), "done")
    drop(name)
    return live, back


def undo(name):
    slot(name)
    folder = store.home() / "backups" / name
    saved = sorted((p for p in folder.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime_ns) if folder.is_dir() else []
    saved = [p for p in saved if not p.name.endswith("-used")]
    if not saved:
        raise SystemExit("There is no backup of %s." % name)
    live = Path(json.loads((folder / "live.json").read_text(encoding="utf-8"))["live"])
    if not live.is_dir():
        raise SystemExit("The skill is not at %s any more. The backup is in %s" % (live, saved[-1]))
    swap(live, saved[-1])
    os.replace(saved[-1], saved[-1].with_name(saved[-1].name + "-used"))
    return live


def drop(name):
    copy, note = slot(name)
    shutil.rmtree(copy, ignore_errors=True)
    if note.exists():
        note.unlink()


def staged():
    p = store.home() / "staged"
    return sorted(x.name for x in p.iterdir() if x.is_dir()) if p.is_dir() else []
