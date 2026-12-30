"""PLAN.md: one page that carries a project from chat to chat."""
import re
from pathlib import Path

from . import store

TEMPLATE = """# %s PLAN
## Goal
(two lines at most)
## Facts
(folders, how to run and test, names, versions)
## Phases
- [ ] P1 (what, which files, done when)
- [ ] P2
## Log
"""
BOX = re.compile(r"^([-*] \[)([ xX])(\]\s+)(.*)$")


def find(folder="."):
    here = Path(folder).resolve()
    for p in [here, *here.parents]:
        if (p / "PLAN.md").is_file():
            return p / "PLAN.md"
        if (p / ".git").exists():
            break
    return None


def new(folder="."):
    p = Path(folder).resolve() / "PLAN.md"
    if p.exists():
        raise SystemExit("There is already a PLAN.md here.")
    store.write_text(p, TEMPLATE % (Path(folder).resolve().name))
    return p


def section(lines, name):
    out, on = [], False
    for l in lines:
        if l.startswith("#"):
            on = l.lstrip("# ").lower().startswith(name)
            continue
        if on and l.strip():
            out.append(l)
    return out


def now(path, facts=True):
    """Goal, facts and the open phase. Not the finished ones."""
    lines = path.read_text(encoding="utf-8").splitlines()
    boxes = [(i, m) for i, m in ((i, BOX.match(l)) for i, l in enumerate(lines)) if m]
    out = section(lines, "goal")[:3] + (section(lines, "facts")[:12] if facts else [])
    done = sum(1 for _, m in boxes if m.group(2) != " ")
    todo = [(i, m) for i, m in boxes if m.group(2) == " "]
    if boxes:
        out.append("Phases: %d of %d done" % (done, len(boxes)))
    if todo:
        i, m = todo[0]
        out.append("NOW: " + m.group(4))
        for l in lines[i + 1:i + 9]:
            if BOX.match(l) or l.startswith("#"):
                break
            if l.strip():
                out.append("  " + l.strip())
        if len(todo) > 1:
            out.append("next: " + todo[1][1].group(4))
    elif boxes:
        out.append("Every phase is done.")
    return "\n".join(out)


def done(path, note=""):
    raw = path.read_text(encoding="utf-8")
    lines = raw.splitlines()
    for i, l in enumerate(lines):
        m = BOX.match(l)
        if m and m.group(2) == " ":
            lines[i] = m.group(1) + "x" + m.group(3) + m.group(4)
            if note:
                at = next((j for j, x in enumerate(lines) if re.match(r"#+\s*log\b", x, re.I)), None)
                entry = "- %s: %s" % (m.group(4).split(" ")[0], note)
                if at is None:
                    lines += ["## Log", entry]
                else:
                    lines.insert(at + 1, entry)
            store.write_text(path, "\n".join(lines) + "\n")
            return m.group(4)
    raise SystemExit("No open phase in PLAN.md.")
