"""Make tool output small and keep what matters.

Rules that every shrinker follows:
  1. The first of every kind of error line stays, word for word.
  2. Everything hidden is counted in the output, never silently gone.
  3. The full text is stored first, so nothing is lost.
  4. If the result is not clearly smaller, the original goes through untouched.
  5. Code and prose are never cut.
"""
import csv
import io
import json
import re
from collections import OrderedDict

from . import store

SMALL = 300          # est. tokens: below this nothing is touched
ANSI = re.compile(r"\x1b(\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(\x07|\x1b\\)|[@-Z\\-_])")
BAD = re.compile(
    r"(?i)(\b(error|errors|err|fail|failed|failure|failures|fatal|panic|exception|critical|denied|refused|timed? ?out|timeout|"
    r"unhandled|uncaught|undefined|cannot|can't|could not|unable|missing|not found|segfault|abort(ed)?|corrupt(ed)?|conflict|"
    r"vulnerabilit(y|ies)|deprecated|warn|warning|killed|oom|traceback)\b|\w+(Error|Exception)\b|^E\s|\bERR!|✗|✖|✘|❌|ত্রুটি|ব্যর্থ|সমস্যা)")
# "0 errors", "no warnings", "failed: 0" are good news, not problems
GOOD = re.compile(r"(?i)\b(0|no|zero)\s+(errors?|failures?|failed|warnings?|vulnerabilities|conflicts?|problems?)\b|"
                  r"\b(errors?|failures?|failed|warnings?|skipped)\s*[:=]\s*0\b")
SUM = re.compile(r"(?i)(\b\d+\s+(passed|failed|passing|failing|skipped|tests?|warnings?|errors?)\b|^(tests?|test suites?|total|summary|result|finished|done|built|compiled|added \d+)\b|exit code)")
VARY = [
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<id>"),
    (re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,64}\b", re.I), "<id>"),
    (re.compile(r"\d+"), "#"),
]


PASSED = re.compile(r"^\s*(✓|✔|√|PASS(ED)?\b|ok\b)|\bPASSED\b")


def shape(line):
    if PASSED.search(line):
        return "passed"  # what went well needs one example
    for pattern, new in VARY:
        line = pattern.sub(new, line)
    return line.strip()


def is_bad(line):
    return bool(BAD.search(GOOD.sub(" ", line)))


def clean(text):
    text = ANSI.sub("", text.replace("\r\n", "\n"))
    if "\r" in text:  # progress bars: only the last state counts
        text = "\n".join(l.rstrip("\r").rsplit("\r", 1)[-1] for l in text.split("\n"))
    return text


# ---------------------------------------------------------------- what is it

CODE_HINT = re.compile(r"^\s*(import |from \w[\w.]* import |def |class |function |const |let |var |export |public |private |package |#include|use |fn |func |return\b|if ?\(|}\s*[;,)]*$|<\?php|@\w+|//|/\*|\*/|#\[|#!|let mut |match |impl |mod |fi$|done$|then$|esac$|else$|elif |if \[|echo |set -|(?i:create|alter|insert|update|drop) (?i:table|index|unique|into|or|view)\b|--[ -]|</?[a-zA-Z!][^>]*>?\s*$)")
CODE_LINE = re.compile(r"([{};,(\[:]|=>|\))\s*$|\w\s?[-+*/|]?= ?\S|\w\(.*\)")
PATH = re.compile(r"^(?:[A-Za-z]:)?[^\s:|<>\"=;]*[/\\][^\s:|<>\"=;]*$")
CLOCK = re.compile(r"^\W?[\d\-/T .]*\d{1,2}:\d\d")
HIT = re.compile(r"^((?:[A-Za-z]:)?[^\s:][^:\n]*?):(\d+)[:\-](.*)$")


def detect(text):
    t = text.strip()
    if not t:
        return "text"
    if t[0] in "[{":
        try:
            json.loads(t)
            return "json"
        except (ValueError, RecursionError):
            pass
    lines = [l for l in t.split("\n") if l.strip()]
    n = len(lines)
    if n >= 3 and all(l.lstrip()[0] == "{" for l in lines[:20]):
        try:
            for l in lines:
                json.loads(l)
            return "jsonl"
        except (ValueError, RecursionError):
            pass
    head = lines[:400]
    if any(l.startswith(("diff --git ", "@@ -")) for l in head) and any(l.startswith(("+++ ", "@@ -")) for l in head):
        return "diff"
    if sum(1 for l in head if HIT.match(l) and not CLOCK.match(l)) > 0.8 * len(head) and n >= 5:
        return "search"
    if n >= 20 and sum(1 for l in lines if PATH.match(l)) == n:
        return "paths"
    strong = sum(1 for l in head if CODE_HINT.match(l))
    if t.startswith("#!") and n > 3:
        return "code"
    if strong >= 3 and not any(CLOCK.match(l) for l in head) and (
            strong > 0.2 * len(head) or strong > 0.06 * len(head) and sum(1 for l in head if CODE_LINE.search(l)) > 0.5 * len(head)):
        return "code"
    says = sum(1 for l in head if re.search(r"[.!?:\u0964][\"')*_]*\s*$", l) and len(l.split()) >= 7)
    if says > 0.5 * len(head) and not any(CLOCK.match(l) or re.search(r"\b(INFO|DEBUG|WARN|ERROR|TRACE)\b", l) for l in head):
        return "text"
    if re.search(r"(?m)^#{1,4} \w", t) and re.search(r"(?m)^\s*[-*] |^```|^\|.*\|$|\]\(", t) and not any(CLOCK.match(l) for l in head):
        return "text"
    if n >= 8:
        for sep in ("\t", ",", ";"):
            counts = [l.count(sep) for l in head]
            if counts[0] >= 2 and sum(1 for c in counts if c == counts[0]) > 0.95 * len(counts):
                return "csv"
    if n >= 8:
        shapes = {shape(l) for l in head}
        if len(shapes) < 0.7 * len(head) or sum(1 for l in head if re.search(r"\d\d:\d\d:\d\d|\b(INFO|DEBUG|WARN|ERROR|TRACE)\b", l)) > 0.3 * len(head):
            return "log"
        if any(is_bad(l) or SUM.search(l) for l in lines) and sum(len(l) for l in head) / len(head) < 140:
            return "log"
    return "text"


# ---------------------------------------------------------------- logs

def shrink_log(text, room):
    lines = text.split("\n")
    n = len(lines)
    keep, seen, bad_seen = set(), {}, {}
    trace = False
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        s = shape(line)
        if line.lstrip().startswith("Traceback (most recent call last)"):
            trace = True
        if trace:
            keep.add(i)
            if line and not line[0].isspace() and not line.lstrip().startswith("Traceback"):
                trace = False
        if is_bad(line):
            bad_seen[s] = bad_seen.get(s, 0) + 1
            if bad_seen[s] <= 2:
                keep.update(j for j in (i - 1, i, i + 1, i + 2) if 0 <= j < n)
        elif SUM.search(line):
            seen[s] = seen.get(s, 0) + 1
            if seen[s] <= 2:
                keep.add(i)
        else:
            seen[s] = seen.get(s, 0) + 1
    keep.update(range(min(4, n)))
    keep.update(range(max(0, n - 8), n))
    # one example of each kind of ordinary line, as long as there is room
    used = sum(store.tokens(lines[i]) for i in keep)
    shown = {shape(lines[i]) for i in keep}
    for i, line in enumerate(lines):
        if used > room:
            break
        s = shape(line)
        if s and s not in shown:
            shown.add(s)
            keep.add(i)
            used += store.tokens(line)
    out, gap = [], []

    def close():
        if gap:
            real = [g for g in gap if lines[g].strip()]
            kinds = {}
            for g in real:
                kinds[shape(lines[g])] = kinds.get(shape(lines[g]), 0) + 1
            if real:
                top = max(kinds, key=kinds.get)
                more = ", %d kinds" % len(kinds) if len(kinds) > 1 else ""
                out.append("[%d lines hidden, %d-%d%s, most: %s]" % (len(real), gap[0] + 1, gap[-1] + 1, more, top[:90]))
            gap.clear()

    for i, line in enumerate(lines):
        if i in keep:
            close()
            out.append(line if len(line) <= 600 else line[:400] + " [%d characters hidden] " % (len(line) - 520) + line[-120:])
        else:
            gap.append(i)
    close()
    rep = [(c, s) for s, c in bad_seen.items() if c > 2]
    if rep:
        out.append("[repeated problems: " + "; ".join("%dx %s" % (c, s[:100]) for c, s in sorted(rep, reverse=True)[:8]) + "]")
    return "\n".join(out)


# ---------------------------------------------------------------- tables

def cell(v):
    if isinstance(v, str):
        s = v
    else:
        s = json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    s = s.replace("\n", "\\n").replace("|", "\\|")
    return s if len(s) <= 240 else s[:200] + "[+%d]" % (len(s) - 200)


def odd_rows(rows, cols):
    """Rows that stand out: a problem word, a rare value in a column, or a number far away."""
    odd = set()
    for i, r in enumerate(rows):
        if any(isinstance(r.get(c), str) and is_bad(r[c]) for c in cols):
            odd.add(i)
    for c in cols:
        vals = [r.get(c) for r in rows]
        nums = [(i, v) for i, v in enumerate(vals) if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if len(nums) > 0.8 * len(rows):
            mean = sum(v for _, v in nums) / len(nums)
            sd = (sum((v - mean) ** 2 for _, v in nums) / len(nums)) ** 0.5
            far = [i for i, v in nums if sd and abs(v - mean) > 4 * sd]
            if len(far) <= 0.05 * len(rows) + 1:
                odd.update(far)
        keys = [json.dumps(v, sort_keys=True, default=str) for v in vals]
        count = {}
        for k in keys:
            count[k] = count.get(k, 0) + 1
        if 1 < len(count) <= 8:
            odd.update(i for i, k in enumerate(keys) if count[k] <= max(1, 0.02 * len(rows)))
    return odd


def table(rows, room, name="rows"):
    cols = list(OrderedDict((k, 1) for r in rows for k in r))
    same = [c for c in cols if len(rows) > 2 and all(c in r and type(r[c]) is type(rows[0].get(c)) and r[c] == rows[0].get(c) for r in rows)]
    vary = [c for c in cols if c not in same]
    lines = ["|".join(cell(r[c]) if c in r else "~" for c in vary) for r in rows]
    n = len(rows)
    out = ["%d %s" % (n, name)]
    if same:
        out.append("same in all: " + ", ".join("%s=%s" % (c, cell(rows[0][c])) for c in same))
    if not vary:
        return out
    out.append("no|" + "|".join(vary))
    if sum(store.tokens(l) for l in lines) <= room:
        return out + ["%d|%s" % (i + 1, l) for i, l in enumerate(lines)]
    each = 2 + sum(store.tokens(l) for l in lines) / n
    fit = max(8, int(room / each))
    odd = odd_rows(rows, vary)
    keep = set(range(min(5, n))) | set(range(max(0, n - 3), n)) | odd
    if len(keep) < fit:  # fill with an even spread
        step = n / (fit - len(keep) + 1)
        keep.update(int(k * step) for k in range(fit - len(keep) + 1) if int(k * step) < n)
    out += ["%d|%s" % (i + 1, lines[i]) for i in sorted(keep)]
    out.append("[%d of %d rows hidden, the numbers show where%s]" % (
        n - len(keep), n, "; the %d that stand out are all shown" % len(odd) if odd else ""))
    return out


def flat(row):
    out = OrderedDict()
    for k, v in row.items():
        if isinstance(v, dict) and v and len(v) <= 12:
            for k2, v2 in v.items():
                out["%s.%s" % (k, k2)] = v2
        else:
            out[str(k)] = v
    return out


def walk(v, room, name, out, depth=0):
    pad = "  " * depth
    if isinstance(v, list) and len(v) >= 3 and all(isinstance(x, dict) for x in v):
        out.extend(pad + l for l in table([flat(x) for x in v], room, name))
    elif isinstance(v, dict):
        if store.tokens(json.dumps(v, ensure_ascii=False)) < 60 or depth > 5:
            out.append(pad + name + ": " + json.dumps(v, ensure_ascii=False, separators=(",", ":")))
            return
        out.append(pad + name + ":")
        for k, x in v.items():
            walk(x, room, str(k), out, depth + 1)
    elif isinstance(v, list) and len(v) > 40 and not any(isinstance(x, (dict, list)) for x in v):
        if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
            out.append(pad + "%s: %d numbers, min %s, max %s, mean %.4g, first %s, last %s" % (
                name, len(v), min(v), max(v), sum(v) / len(v), v[:5], v[-3:]))
        else:
            bad = [x for x in v[10:-5] if isinstance(x, str) and is_bad(x)]
            out.append(pad + "%s: %d values: %s [%d hidden] %s" % (
                name, len(v), ", ".join(map(cell, v[:10] + bad)), len(v) - 15 - len(bad), ", ".join(map(cell, v[-5:]))))
    else:
        s = json.dumps(v, ensure_ascii=False, separators=(",", ":"))
        out.append(pad + name + ": " + s)


def shrink_json(text, room):
    out = []
    walk(json.loads(text), room, "data", out)
    return "\n".join(out)


def shrink_jsonl(text, room):
    rows = [json.loads(l) for l in text.split("\n") if l.strip()]
    if not all(isinstance(r, dict) for r in rows):
        return text
    return "\n".join(table([flat(r) for r in rows], room, "lines"))


def shrink_csv(text, room):
    sep = max("\t,;", key=text.split("\n", 1)[0].count)
    rows = [r for r in csv.reader(io.StringIO(text.strip()), delimiter=sep) if r]
    head = rows[0]
    if len(set(head)) != len(head) or any(len(r) != len(head) for r in rows):
        return shrink_log(text, room)

    def num(v):
        try:
            return float(v) if re.fullmatch(r"-?\d+(\.\d+)?", v) else v
        except (ValueError, RecursionError):
            return v
    data = [OrderedDict(zip(head, r)) for r in rows[1:]]
    typed = [OrderedDict((k, num(v)) for k, v in r.items()) for r in data]
    odd = odd_rows(typed, head)
    out = table(data, room, "rows")
    shown = {int(l.split("|", 1)[0]) - 1 for l in out if re.match(r"\d+\|", l)}
    extra = sorted(odd - shown)
    if extra:
        out.append("also stands out:")
        vary = out[[i for i, l in enumerate(out) if l.startswith("no|")][0]].split("|")[1:]
        out += ["%d|%s" % (i + 1, "|".join(cell(data[i][c]) for c in vary)) for i in extra]
    return "\n".join(out)


# ---------------------------------------------------------------- search hits and diffs

def shrink_search(text, room):
    files, rest = OrderedDict(), []
    for line in text.split("\n"):
        m = HIT.match(line)
        if m:
            files.setdefault(m.group(1), []).append((m.group(2), m.group(3).strip()))
        elif line.strip() and line.strip() != "--":
            rest.append(line)
    total = sum(map(len, files.values()))
    cut = 0
    if len(files) > 1:  # the shared start of every path is written once
        first = re.split(r"(?<=[/\\])", next(iter(files)))[:-1]
        while first and not all(f.startswith("".join(first)) for f in files):
            first.pop()
        cut = len("".join(first))
    per = max(1, min(12, int(room / 20 / max(1, len(files)))))
    out = ["%d hits in %d files%s" % (total, len(files), ", all in " + next(iter(files))[:cut] if cut else "")]
    used, only = 0, []
    for f, hits in sorted(files.items(), key=lambda x: -len(x[1])):
        defs = [h for h in hits[per:] if re.search(r"^\s*(export |public |async |static )*(def|class|function|func|fn|interface|type|struct|enum)\b", h[1])]
        block = ["%s (%d)" % (f[cut:], len(hits))]
        block += ["  %s: %s" % (n, t if len(t) <= 160 else t[:140] + " [+%d]" % (len(t) - 140)) for n, t in hits[:per] + defs]
        if len(hits) > per + len(defs):
            here = {n for n, _ in hits[:per] + defs}
            left = [n for n, _ in hits if n not in here]
            block.append("  [%d more, lines %s%s]" % (len(left), ",".join(left[:12]), ",..." if len(left) > 12 else ""))
        used += sum(map(store.tokens, block))
        if used > room * 1.3 and len(out) > 1:
            only.append("%s (%d)" % (f[cut:], len(hits)))
        else:
            out += block
    if only:
        out.append("[%d more files: %s%s]" % (len(only), ", ".join(only[:60]), ", ..." if len(only) > 60 else ""))
    return "\n".join(out + rest)


def shrink_paths(text, room):
    """Every folder once, its files behind it. Nothing is left out."""
    by = OrderedDict()
    for line in text.split("\n"):
        if line.strip():
            m = re.match(r"(.*[/\\])(.*)$", line.strip())
            here, name = m.groups() if m else ("", line.strip())
            by.setdefault(here, []).append(name or ".")
    return "%d paths in %d folders\n" % (sum(map(len, by.values())), len(by)) + "\n".join("%s  %s" % (k, " ".join(v)) for k, v in by.items())


LOCKS = re.compile(r"(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|poetry\.lock|uv\.lock|Cargo\.lock|composer\.lock|Gemfile\.lock|go\.sum|\.min\.(js|css)|\.map)$")


def shrink_diff(text, room):
    out, block = [], []

    def flush():
        """Inside one hunk keep changes and one line of context on each side."""
        marks = [i for i, l in enumerate(block) if l[:1] in "+-\\"]
        keep = {j for i in marks for j in (i - 1, i, i + 1)}
        out.extend(l for i, l in enumerate(block) if i in keep)
        block.clear()

    skip, plus, minus, name = False, 0, 0, ""

    def end():
        if skip:
            out.append("[machine made file: +%d -%d lines hidden]" % (plus, minus))

    hunk = False
    for line in text.split("\n"):
        if line.startswith("diff --git ") or (line.startswith("--- ") and not hunk):
            flush()
            if line.startswith("diff --git "):
                end()
                name = line.split(" b/", 1)[-1]
                skip, plus, minus = bool(LOCKS.search(name)), 0, 0
            hunk = False
            out.append(line)
        elif skip:
            plus += line.startswith("+") and not line.startswith("+++ ")
            minus += line.startswith("-") and not line.startswith("--- ")
        elif line.startswith("@@"):
            flush()
            hunk = True
            out.append(line)
        elif hunk:
            block.append(line)
        elif not line.startswith("index "):
            out.append(line)
    flush()
    end()
    return "\n".join(out)


def shrink_text(text, room):
    """Prose stays. Only a paragraph that is there twice goes."""
    seen, out, hidden = set(), [], 0
    for part in re.split(r"\n\s*\n", text):
        k = " ".join(part.split())
        if len(k) > 80 and k in seen:
            hidden += 1
            continue
        seen.add(k)
        out.append(part)
    return "\n\n".join(out) + ("\n\n[%d repeated paragraphs hidden]" % hidden if hidden else "")


KINDS = {"log": shrink_log, "json": shrink_json, "jsonl": shrink_jsonl, "csv": shrink_csv,
         "search": shrink_search, "diff": shrink_diff, "paths": shrink_paths, "text": shrink_text}


def shrink(text, kind="auto", room=1200, how="python saver.py get", note=True):
    """Returns (new text, kind, tokens before, tokens after, key or None)."""
    before = store.tokens(text)
    if before < SMALL:
        return text, "small", before, before, None
    body = clean(text)
    if kind == "auto":
        kind = detect(body)
    try:
        small = KINDS[kind](body, room) if kind in KINDS else body
    except Exception:
        small = body  # whatever the text is: better long than lost
    if store.tokens(small) + 40 > 0.85 * before:
        return text, kind, before, before, None
    key = store.keep_full(text)
    foot = "[saver: %s, about %d of %d tokens. Full text: %s %s --lines 1-80 | --grep WORD]" % (
        kind, store.tokens(small) + 40, before, how, key)
    small = small.rstrip("\n") + "\n" + foot
    after = store.tokens(small)
    if note:
        store.log_saving(kind, before, after)
    return small, kind, before, after, key
