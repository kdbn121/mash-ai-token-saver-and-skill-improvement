"""Everything that is kept on disk: full texts, savings, notes, lessons, model ladder.

One folder, plain JSON lines, no database, no network. Default ~/.mash-saver.
"""
import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

KEEP_DAYS = 7


def home():
    p = Path(os.environ.get("MASH_SAVER_HOME") or Path.home() / ".mash-saver")
    if not p.exists():
        p.mkdir(parents=True, exist_ok=True)
        try:
            p.chmod(0o700)
        except OSError:
            pass
    return p


PIECES = re.compile(r"[A-Za-z]+|\d+|[^\x00-\x7f]+|[^\w\s]+|\n+|_")


def tokens(text):
    """Estimate, no tokenizer needed. Compared with a real one in tests/bench.py -v."""
    n = 0.0
    for p in PIECES.findall(text):
        c = p[0]
        if c.isascii() and c.isalpha():
            n += 1 + max(0, len(p) - 6) / 5
        elif c.isascii() and c.isdigit():
            n += (len(p) + 2) // 3
        elif not c.isascii():
            n += len(p) / 2.2 + 0.3
        elif c == "\n":
            n += 0.6
        else:
            n += (len(p) + 1) // 2 * 0.85
    return int(n + 0.999)


# ---------------------------------------------------------------- files

def read_rows(name):
    p = home() / name
    if not p.exists():
        return []
    rows = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue  # a half written line must not lose the rest
        if isinstance(row, dict):
            rows.append(row)
    return rows


def add_row(name, row):
    p = home() / name
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_text(path, text):
    """Write beside the target, then swap, so a crash never leaves half a file."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def write_rows(name, rows):
    write_text(home() / name, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


class lock:
    """Two agents may write at once. A folder is an atomic lock on every system."""

    def __enter__(self):
        self.path = home() / ".lock"
        for _ in range(100):
            try:
                self.path.mkdir()
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > 10:
                        self.path.rmdir()
                        continue
                except OSError:
                    pass
                time.sleep(0.05)
        raise SystemExit("Another saver is busy. Try again in a few seconds.")

    def __exit__(self, *_):
        try:
            self.path.rmdir()
        except OSError:
            pass


# ---------------------------------------------------------------- full texts

def keep_full(text):
    folder = home() / "full"
    folder.mkdir(exist_ok=True)
    now = time.time()
    for old in folder.iterdir():
        try:
            if now - old.stat().st_mtime > KEEP_DAYS * 86400:
                old.unlink()
        except OSError:
            pass
    key = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:10]
    write_text(folder / (key + ".txt"), text)
    try:
        (folder / (key + ".txt")).chmod(0o600)
    except OSError:
        pass
    return key


def get_full(key):
    if not re.fullmatch(r"[0-9a-f]{6,10}", key or ""):
        raise SystemExit("A key looks like 3fa91c07be.")
    hits = list((home() / "full").glob(key + "*.txt"))
    if not hits:
        raise SystemExit("No text with this key. Full texts are kept for %d days." % KEEP_DAYS)
    with open(hits[0], encoding="utf-8", newline="") as f:
        return f.read()


def log_saving(kind, before, after):
    add_row("savings.jsonl", {"t": int(time.time()), "kind": kind, "before": before, "after": after})


# ---------------------------------------------------------------- words

SPLIT = re.compile(r"[^\w\u0900-\u0dff\u200c\u200d]+")  # keeps Bangla and Hindi vowel signs
STOP = set("the a an and or of to in on is are was were be it this that for with from at by as not no".split())


def words(text):
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    out = []
    for w in SPLIT.split(text.lower().replace("_", " ")):
        if w and w not in STOP:
            out.append(w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w)
    return out


def rank(query, docs):
    """BM25 over (id, text) pairs. Best first."""
    q = set(words(query))
    bags = [(i, words(t)) for i, t in docs]
    if not q or not bags:
        return []
    avg = sum(len(b) for _, b in bags) / len(bags) or 1
    score = {}
    for w in q:
        having = sum(1 for _, b in bags if w in b)
        if not having:
            continue
        idf = math.log(1 + (len(bags) - having + 0.5) / (having + 0.5))
        for i, b in bags:
            tf = b.count(w)
            if tf:
                score[i] = score.get(i, 0) + idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * len(b) / avg))
    return sorted(score, key=lambda i: -score[i])


def alike(a, b):
    a, b = set(words(a)), set(words(b))
    return len(a & b) / len(a | b) if a and b else 0.0


# ---------------------------------------------------------------- secrets

SECRETS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S), "[secret removed]"),
    (re.compile(r"\b(sk|pk|rk)[-_](live|test|ant|proj|or)[-_][\w-]{10,}"), "[secret removed]"),
    (re.compile(r"\bsk-[A-Za-z0-9]{20,}"), "[secret removed]"),
    (re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|glpat-[\w-]{16,}|xox[abprs]-[\w-]{10,}|hf_[A-Za-z0-9]{20,})"), "[secret removed]"),
    (re.compile(r"\b(AKIA|ASIA)[A-Z0-9]{16}\b"), "[secret removed]"),
    (re.compile(r"\bAIza[\w-]{30,}"), "[secret removed]"),
    (re.compile(r"\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{5,}"), "[secret removed]"),
    (re.compile(r"(\w+://[^\s:/@]+:)[^\s@/]+(@)"), r"\1[secret removed]\2"),
    (re.compile(r"(?i)\b(bearer)\s+[\w.~+/-]{12,}=*"), r"\1 [secret removed]"),
    (re.compile(r"(?i)([\w-]*(?:password|passwd|secret|api[_-]?key|access[_-]?key|auth[_-]?token|access[_-]?token)\w*[\"']?\s*[:=]\s*[\"']?)(?!\[secret)[^\s\"',;]{4,}"), r"\1[secret removed]"),
]


def no_secrets(text):
    for pattern, new in SECRETS:
        text = pattern.sub(new, text)
    return text


# ---------------------------------------------------------------- project

def project(folder=None):
    folder = Path(folder or os.getcwd()).resolve()
    for p in [folder, *folder.parents]:
        if (p / ".git").exists() or (p / "PLAN.md").exists():
            return p.name or "root"
    return folder.name or "root"


# ---------------------------------------------------------------- notes

NOTE_KINDS = ("decision", "fix", "fact", "warning", "todo")


def notes(where=None):
    rows = read_rows("notes.jsonl")
    return [r for r in rows if where in (None, r.get("project"))]


def note_add(title, text="", kind="fact", where=None, files=None, replaces=None):
    if kind not in NOTE_KINDS:
        raise SystemExit("Kind must be one of: " + ", ".join(NOTE_KINDS))
    title = no_secrets(" ".join(title.split()))[:140]
    if not title:
        raise SystemExit("A note needs a title.")
    where = where or project()
    with lock():
        rows = read_rows("notes.jsonl")
        for r in rows:
            if not r.get("old") and r["project"] == where and r["title"] == title and r["text"] == no_secrets(text):
                return r["id"], "already there"
        new = max([r["id"] for r in rows] or [0]) + 1
        if replaces:
            hit = [r for r in rows if r["id"] == replaces]
            if not hit:
                raise SystemExit("There is no note %d to replace." % replaces)
            hit[0]["old"] = new
        rows.append({"id": new, "t": int(time.time()), "project": where, "kind": kind,
                     "title": title, "text": no_secrets(text), "files": files or []})
        write_rows("notes.jsonl", rows)
    return new, "saved"


def note_line(r):
    day = time.strftime("%Y-%m-%d", time.localtime(r["t"]))
    old = "  (replaced by %d)" % r["old"] if r.get("old") else ""
    return "%d  %s  %s  %s%s" % (r["id"], day, r["kind"], r["title"], old)


def note_find(query, where=None, limit=8):
    rows = [r for r in notes(where) if not r.get("old")]
    by = {r["id"]: r for r in rows}
    docs = [(r["id"], " ".join([r["title"], r["title"], r["kind"], r["text"], " ".join(r["files"])])) for r in rows]
    return [by[i] for i in rank(query, docs)[:limit]]


def note_full(r):
    out = [note_line(r)]
    if r["files"]:
        out.append("Files: " + ", ".join(r["files"]))
    if r["text"]:
        out.append(r["text"])
    return "\n".join(out)


def note_forget(ids):
    with lock():
        rows = read_rows("notes.jsonl")
        left = [r for r in rows if r["id"] not in ids]
        for r in left:
            if r.get("old") in ids:
                r.pop("old")
        write_rows("notes.jsonl", left)
    return len(rows) - len(left)


# ---------------------------------------------------------------- lessons

def lesson_add(skill, saw, want, who="self", proof=""):
    saw, want, proof = (no_secrets(" ".join(x.split())) for x in (saw, want, proof))
    if not saw or not want:
        raise SystemExit("A lesson needs both: what happened (--saw) and what should happen (--want).")
    now = int(time.time())
    with lock():
        rows = read_rows("lessons.jsonl")
        best = None
        for r in rows:
            if r["skill"] == skill:
                s = alike(r["saw"] + " " + r["want"], saw + " " + want)
                if s >= 0.45 and (best is None or s > best[0]):
                    best = (s, r)
        if best:
            r = best[1]
            back = r["state"] == "done"
            r["seen"].append({"t": now, "who": who, "proof": proof or saw})
            if back:
                r["state"], r["again"] = "open", True
            word = "It came back after a fix" if back else "Seen before"
        else:
            r = {"id": max([x["id"] for x in rows] or [0]) + 1, "skill": skill, "saw": saw, "want": want,
                 "state": "open", "seen": [{"t": now, "who": who, "proof": proof or saw}]}
            rows.append(r)
            word = "New"
        write_rows("lessons.jsonl", rows)
    return r, word


def lesson_step(r):
    """What the proof allows. One slip is not a rule."""
    n = len(r["seen"])
    if r["skill"].startswith("new:"):
        return "propose the skill" if n >= 3 else "wait (%d of 3)" % n
    if r.get("again"):
        return "make a check, words did not work"
    if n >= 2 or any(s["who"] == "user" for s in r["seen"]):
        return "ready"
    return "wait (%d of 2)" % n


def lesson_ready(r):
    return not lesson_step(r).startswith("wait")


def lesson_line(r):
    return "%d  [%s]  %s  saw: %s  want: %s  (%dx)" % (
        r["id"], lesson_step(r) if r["state"] == "open" else r["state"], r["skill"], r["saw"], r["want"], len(r["seen"]))


def lesson_close(ids, state):
    with lock():
        rows = read_rows("lessons.jsonl")
        n = 0
        for r in rows:
            if r["id"] in ids:
                r["state"] = state
                n += 1
        write_rows("lessons.jsonl", rows)
    return n


# ---------------------------------------------------------------- model ladder

LEVELS = ("light", "middle", "strong")


def ladder():
    p = home() / "ladder.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def ladder_save(rows):
    with lock():
        write_text(home() / "ladder.json", json.dumps(rows, ensure_ascii=False, indent=1))


def ladder_pick(need):
    """Cheapest that is strong enough and not used up. Else the strongest one left, and say so."""
    now, want = time.time(), LEVELS.index(need)
    free = [r for r in ladder() if r.get("out_until", 0) <= now]
    good = [r for r in free if LEVELS.index(r["level"]) >= want]
    if good:
        return min(good, key=lambda r: LEVELS.index(r["level"])), True
    if free:
        return max(free, key=lambda r: LEVELS.index(r["level"])), False
    return None, False


def git_top(folder):
    try:
        r = subprocess.run(["git", "-C", str(folder), "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=5)
        return Path(r.stdout.strip()) if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None
