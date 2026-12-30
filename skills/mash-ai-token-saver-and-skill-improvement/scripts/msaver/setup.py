"""Look at a project and at the installed skills. Reads only, changes nothing."""
import json
import re
from pathlib import Path

from . import improve, store

HOMES = [".claude/skills", ".agents/skills", ".codex/skills", ".gemini/skills", ".cursor/skills", ".config/opencode/skills"]


def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def text(path, limit=200000):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")[:limit]
    except OSError:
        return ""


def scan(folder):
    """At most two tips of each kind, each with the reason found in the project."""
    root = Path(folder).resolve()
    if not root.is_dir():
        raise SystemExit("Not a folder: %s" % root)
    skip = {"node_modules", ".git", "vendor", "dist", "build", ".venv", "venv", "__pycache__", ".next", "target"}
    names, count, big = set(), 0, []
    todo = [(root, 0)]
    while todo and count < 20000:
        here, depth = todo.pop()
        try:
            items = list(here.iterdir())
        except OSError:
            continue
        for p in items:
            if p.is_symlink():
                continue
            if p.is_dir():
                if p.name not in skip and depth < 6:
                    names.add(p.relative_to(root).as_posix() + "/")
                    todo.append((p, depth + 1))
            else:
                count += 1
                rel = p.relative_to(root).as_posix()
                names.add(rel)
                try:
                    if p.suffix.lower() in (".py", ".js", ".ts", ".tsx", ".jsx", ".php", ".java", ".kt", ".dart", ".go", ".rs", ".cs", ".html") and p.stat().st_size > 60000:
                        big.append(rel)
                except OSError:
                    pass
    pkg = load(root / "package.json")
    deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
    scripts = pkg.get("scripts") or {}
    py = text(root / "pyproject.toml") + text(root / "requirements.txt")
    rules = [n for n in ("CLAUDE.md", "AGENTS.md", "GEMINI.md") if n in names]
    settings = text(root / ".claude/settings.json") + text(root / ".claude/settings.local.json")
    mcp = json.dumps(load(root / ".mcp.json")).lower()

    def has(*x):
        return next((d for d in x if d in deps or re.search(r"(?mi)^[\s\"']*%s\b" % re.escape(d), py)), None)

    def file(pattern):
        return next((n for n in sorted(names, key=lambda n: ("test" in n, n.count("/"), n)) if re.search(pattern, n)), None)

    tips = {"Hooks (run by themselves)": [], "Skills (for work that repeats)": [], "Helpers (a second pair of eyes)": [],
            "Connections (MCP)": [], "Fewer tokens": []}

    def tip(kind, what, why):
        tips[kind].append((what, why))

    H, S, A, M, T = tips
    env = file(r"(^|/)\.env(\.(?!example|sample|template|dist)\w+)?$")
    if env and ".env" not in settings:
        tip(H, "Block edits and reads of .env files", "%s is in the project and nothing guards it" % env)
    fmt = has("prettier", "biome", "@biomejs/biome", "ruff", "black", "eslint")
    if fmt and "PostToolUse" not in settings:
        tip(H, "Run %s on every file right after an edit" % fmt, "%s is installed, no hook uses it" % fmt)
    test = scripts.get("test") if "no test specified" not in str(scripts.get("test")) else None
    if test or file(r"(^|/)tests?/") or has("pytest", "vitest", "jest"):
        tip(H, "Run the tests before the agent says it is finished", "tests are here%s" % (": " + str(test)[:60] if test else ""))
    if file(r"(^|/)(migrations|prisma)/"):
        tip(S, "new-migration: make, check and roll back a database change", "found %s" % file(r"(^|/)(migrations|prisma)/"))
    if file(r"\.github/workflows/.+\.ya?ml$") or scripts.get("deploy") or scripts.get("release"):
        tip(S, "ship: tests, version number, zip or deploy, note", "found %s" % (file(r"\.github/workflows/.+\.ya?ml$") or "a deploy script"))
    if file(r"(openapi|swagger)\.(ya?ml|json)$") or file(r"(^|/)(api|routes)/"):
        tip(S, "new-endpoint: route, check of the input, test, docs", "found %s" % (file(r"(openapi|swagger)\.(ya?ml|json)$") or file(r"(^|/)(api|routes)/")))
    if has("stripe", "paddle", "next-auth", "passport", "@auth/core", "bcrypt", "jsonwebtoken", "djangorestframework") or file(r"(?i)(^|/)(auth|login|payments?)[^/]*(/|\.\w+$)"):
        tip(A, "security-reviewer for login and payment code", "found %s" % (has("stripe", "paddle", "next-auth", "passport", "@auth/core", "bcrypt", "jsonwebtoken", "djangorestframework") or file(r"(?i)(^|/)(auth|login|payments?)[^/]*(/|\.\w+$)")))
    if count > 400:
        tip(A, "code-reviewer that reads the change alone and reports back short", "%d files, too many for one chat" % count)
    db = has("@supabase/supabase-js", "supabase", "prisma", "@prisma/client", "pg", "mysql2", "psycopg2", "psycopg", "mongoose")
    if db and "supabase" not in mcp and "postgres" not in mcp:
        tip(M, "a database connection, with a user that can only read", "the project uses %s" % db)
    if has("react", "vue", "svelte", "next", "@angular/core") and "playwright" not in mcp:
        tip(M, "a browser (Playwright) to look at the real page", "the project has screens (%s)" % has("next", "react", "vue", "svelte", "@angular/core"))
    for r in rules:
        n = store.tokens(text(root / r))
        if n > 1500:
            tip(T, "Shorten %s, now about %d tokens" % (r, n), "it is sent with every single message")
    if "PLAN.md" not in names:
        tip(T, "Make a PLAN.md: saver.py plan new", "a new chat reads one page and not the whole project")
    if big:
        tip(T, "Use outline for " + ", ".join(sorted(big)[:3]), "%d files are over 60 KB" % len(big))
    if not rules:
        tip(T, "Add a short CLAUDE.md or AGENTS.md: how to run, test, build", "there is none, so every chat finds it out again")
    out = ["%s, %d files" % (root.name, count)]
    for kind, rows in tips.items():
        if rows:
            out.append(kind)
            out += ["- %s\n    why: %s" % r for r in rows[:2]]
    if len(out) == 1:
        out.append("Nothing to add. The set-up fits.")
    return "\n".join(out)


def skill_folders(extra=()):
    roots = [Path(e).expanduser() for e in extra] or [Path.home() / h for h in HOMES] + [Path.cwd() / h for h in HOMES[:2]]
    if not extra:
        cache = Path.home() / ".claude/plugins"
        roots += [p for p in cache.glob("**/skills") if p.is_dir()] if cache.is_dir() else []
    seen, out = set(), []
    for r in roots:
        if not r.is_dir():
            continue
        for main in sorted(r.glob("*/SKILL.md")):
            real = main.resolve()
            if real not in seen:
                seen.add(real)
                out.append(main)
    return out


def cost(extra=()):
    """What the installed skills cost before any work starts: every name and description is sent along."""
    rows = []
    for main in skill_folders(extra):
        body = text(main)
        meta, _ = improve.front(body)
        meta = meta or {}
        name = meta.get("name") or main.parent.name
        desc = meta.get("description", "")
        rows.append((store.tokens(name + " " + desc), name, desc, main.parent, store.tokens(body)))
    if not rows:
        return "No skills found. Name a folder: setup cost --in FOLDER"
    total = sum(r[0] for r in rows)
    out = ["%d skills. Their names and descriptions: about %d tokens, before you type a word" % (len(rows), total)]
    by = {}
    for r in rows:
        by.setdefault(r[1], []).append(r)
    twice = {k: v for k, v in by.items() if len(v) > 1}
    if twice:
        out.append("There twice, one copy is enough: " + ", ".join("%s (%dx)" % (k, len(v)) for k, v in sorted(twice.items())[:15]))
    one = [v[0] for v in by.values()]
    pairs = []
    if len(one) <= 800:
        bags = [(set(store.words(r[2])), r) for r in one]
        for i, (a, x) in enumerate(bags):
            for b, y in bags[i + 1:]:
                if len(a) > 5 and len(b) > 5 and len(a & b) / len(a | b) > 0.6:
                    pairs.append((x[1], y[1]))
    if pairs:
        out.append("Say nearly the same, the agent may mix them up: " + "; ".join("%s and %s" % p for p in pairs[:8]) +
                   (" [%d more]" % (len(pairs) - 8) if len(pairs) > 8 else ""))
    out.append("Longest descriptions:")
    out += ["  %4d  %s" % (r[0], r[1]) for r in sorted(one, reverse=True, key=lambda r: r[0])[:8]]
    return "\n".join(out)
