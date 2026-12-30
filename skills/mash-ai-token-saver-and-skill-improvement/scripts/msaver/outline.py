"""A map of one file: names and line numbers, so only the needed part is read."""
import ast
import re
from pathlib import Path

NAME = r"([A-Za-z_$][\w$]*)"
MOD = r"(?:(?:export|default|public|private|protected|internal|static|final|abstract|async|override|open|sealed|data|virtual|suspend|inline|pub(?:\([a-z]+\))?|unsafe|extern|const|partial|readonly)\s+)*"
RULES = {
    "js": [r"^\s*" + MOD + r"(?:function\s*\*?|class|interface|enum|type|namespace)\s+" + NAME,
           r"^\s*(?:export\s+)?(?:const|let|var)\s+" + NAME + r"\s*(?::[^=]+)?=\s*(?:async\s*)?(?:function|\([^)]*\)\s*(?::[^=]+)?=>|\w+\s*=>|React\.|memo\(|forwardRef)",
           r"^\s+" + MOD + r"(?:get\s+|set\s+|\*\s*)?(?!if\b|for\b|while\b|switch\b|catch\b|return\b|function\b)" + NAME + r"\s*(?:<[^>]*>)?\([^;]*\)\s*(?::\s*[^{]+)?\{\s*$"],
    "go": [r"^func\s+(?:\([^)]*\)\s*)?" + NAME, r"^type\s+" + NAME],
    "rs": [r"^\s*" + MOD + r"(?:fn|struct|enum|trait|mod|type|macro_rules!)\s+" + NAME, r"^\s*impl(?:<[^>]*>)?\s+(?:[\w:<>, ]+\s+for\s+)?" + NAME],
    "c": [r"^\s*" + MOD + r"(?:class|struct|interface|enum|record|union|namespace|trait|object|extension|protocol|mixin)\s+" + NAME,
          r"^\s*" + MOD + r"(?:fun|func|function|def)\s+(?:<[^>]*>\s*)?(?:[\w.]+\.)?" + NAME,
          r"^\s*" + MOD + r"(?!return\b|else\b|new\b|throw\b|await\b|if\b)[\w<>\[\],.?*&:]+[\s*&]+(?!if\b|for\b|while\b|switch\b|catch\b)" + NAME + r"\s*\([^;=]*\)?\s*(?:const\s*)?(?:throws [\w., ]+)?\{?\s*$"],
    "rb": [r"^\s*(?:def|class|module)\s+(?:self\.)?([\w:?!]+)"],
    "sh": [r"^\s*(?:function\s+)?([\w-]+)\s*\(\)\s*\{"],
    "sql": [r"(?i)^\s*create\s+(?:or\s+replace\s+)?(?:temp\w*\s+)?(?:table|view|function|procedure|index|trigger|type)\s+(?:if\s+not\s+exists\s+)?[\"`]?([\w.]+)"],
    "md": [r"^(#{1,6}\s+.+)$"],
    "css": [r"^([^\s@{}/*][^{}]*)\{", r"^(@(?:media|supports|layer|keyframes)[^{]*)\{"],
}
KIND = {}
for k, ext in {"js": "js jsx ts tsx mjs cjs mts cts vue svelte", "go": "go", "rs": "rs",
               "c": "c h cc cpp hpp cxx cs java kt kts swift dart php scala groovy m mm",
               "rb": "rb", "sh": "sh bash zsh", "sql": "sql", "md": "md mdx markdown", "css": "css scss less"}.items():
    for e in ext.split():
        KIND["." + e] = k


def python_parts(text):
    out = []

    def go(node, depth, inside):
        for n in ast.iter_child_nodes(node):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                first = min([n.lineno] + [d.lineno for d in n.decorator_list])
                if isinstance(n, ast.ClassDef):
                    label = "class " + n.name
                else:
                    a = n.args
                    names = [x.arg for x in a.posonlyargs + a.args] + (["*" + a.vararg.arg] if a.vararg else []) + \
                        [x.arg for x in a.kwonlyargs] + (["**" + a.kwarg.arg] if a.kwarg else [])
                    label = "def %s(%s)" % (n.name, ", ".join(names))
                out.append((first, n.end_lineno, depth, label, inside + n.name))
                go(n, depth + 1, inside + n.name + ".")
            elif not isinstance(n, ast.expr):
                go(n, depth, inside)
    go(ast.parse(text), 0, "")
    return out


BLANK = re.compile(r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`|//[^\n]*|/\*.*?\*/", re.S)


def blank(text):
    """Strings and comments become spaces, line breaks stay, so braces can be counted."""
    return BLANK.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


def brace_end(bare, start):
    depth, seen = 0, False
    for i in range(start, len(bare)):
        for ch in bare[i]:
            if ch == "{":
                depth += 1
                seen = True
            elif ch == "}":
                depth -= 1
        if seen and depth <= 0:
            return i + 1
        if not seen and (bare[i].rstrip().endswith(";") or i - start > 12):
            return i + 1
    return len(bare)


def parts(path, text):
    """(first line, last line, depth, label, full name)"""
    ext = Path(path).suffix.lower()
    if ext in (".py", ".pyi"):
        try:
            return python_parts(text)
        except (SyntaxError, ValueError):
            return []
    kind = KIND.get(ext)
    if not kind:
        return []
    lines = text.split("\n")
    out = []
    if kind == "md":
        fence = False
        for i, l in enumerate(lines):
            if l.lstrip().startswith(("```", "~~~")):
                fence = not fence
            elif not fence and re.match(r"#{1,6}\s", l):
                out.append([i + 1, len(lines), len(l) - len(l.lstrip("#")) - 1, l.strip(), l.lstrip("# ").strip()])
        for a, x in enumerate(out):
            for y in out[a + 1:]:
                if y[2] <= x[2]:
                    x[1] = y[0] - 1
                    break
        return [tuple(x) for x in out]
    bare = lines if kind in ("sh", "rb", "sql") else blank(text).split("\n")
    rules = [re.compile(r) for r in RULES[kind]]
    for i, l in enumerate(bare):
        if len(l) > 400 or re.match(r"\s*(type\s+)?[\w$]+,?\s*$", l):
            continue
        for r in rules:
            m = r.match(l)
            if m:
                if kind in ("rb", "sql"):
                    end = None
                else:
                    end = brace_end(bare, i)
                width = len(l) - len(l.lstrip())
                out.append([i + 1, end, width, lines[i].strip().rstrip("{").strip()[:140], m.group(1).strip()])
                break
    for a, x in enumerate(out):
        if x[1] is None:
            x[1] = next((y[0] - 1 for y in out[a + 1:] if y[2] <= x[2]), len(lines))
    widths = sorted({x[2] for x in out})
    return [(x[0], x[1], widths.index(x[2]), x[3], x[4]) for x in out]


def outline(path, text):
    found = parts(path, text)
    n = text.count("\n") + 1
    if not found:
        return None
    return "\n".join(["%s, %d lines" % (path, n)] +
                     ["%s%d-%d %s" % ("  " * min(d, 4), a, b, label) for a, b, d, label, _ in found])


def show(path, text, name):
    found = parts(path, text)
    low = name.lower()
    hits = [p for p in found if p[4].lower() == low] or [p for p in found if p[4].lower().split(".")[-1] == low] or \
           [p for p in found if low in p[4].lower()]
    if not hits:
        return None
    lines = text.split("\n")
    out = []
    for a, b, _, _, full in hits[:5]:
        out.append("%s:%d-%d %s" % (path, a, b, full))
        out += ["%d\t%s" % (i, lines[i - 1]) for i in range(a, min(b, len(lines)) + 1)]
    if len(hits) > 5:
        out.append("[%d more with this name]" % (len(hits) - 5))
    return "\n".join(out)
