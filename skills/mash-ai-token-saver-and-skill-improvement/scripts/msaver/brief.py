"""The short start of a new chat: plan, newest notes, open lessons."""
import time

from . import improve, plan, store


def brief(folder=".", limit=500):
    out = []
    p = plan.find(folder)
    if p:
        out += ["PLAN.md", plan.now(p)]
    where = store.project(folder)
    rows = [r for r in store.notes(where) if not r.get("old")]
    if rows:
        first = {"warning": 0, "todo": 1, "decision": 2, "fix": 3, "fact": 4}
        fresh = sorted(rows, key=lambda r: (r["t"] < time.time() - 14 * 86400, first[r["kind"]], -r["t"]))[:7]
        out.append("Notes for %s (%d). One in full: note show ID. More: note find WORDS" % (where, len(rows)))
        out += [store.note_line(r) for r in fresh]
    ready = [r for r in store.read_rows("lessons.jsonl") if r["state"] == "open" and store.lesson_ready(r)]
    if ready:
        out.append("Lessons ready for a skill change, ask the user first: " +
                   ", ".join(sorted({r["skill"] for r in ready})) + ". See: lesson list")
    if improve.staged():
        out.append("Skill changes waiting for a yes: " + ", ".join(improve.staged()))
    while out and store.tokens("\n".join(out)) > limit and len(out) > 2:
        out.pop(-1)
    text = "\n".join(out)
    return text if store.tokens(text) <= limit * 1.5 else text[:limit * 4] + " [cut, read PLAN.md]"
