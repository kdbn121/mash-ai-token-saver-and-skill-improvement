"""python -m unittest discover -s tests"""
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "mash-ai-token-saver-and-skill-improvement"
SAVER = SKILL / "scripts" / "saver.py"
sys.path.insert(0, str(SKILL / "scripts"))
from msaver import improve, outline, shrink, store  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        os.environ["MASH_SAVER_HOME"] = str(self.dir / "home")
        self.work = self.dir / "shop"
        self.work.mkdir()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def saver(self, *args, stdin=None, code=0, cwd=None):
        r = subprocess.run([sys.executable, str(SAVER), *map(str, args)], input=stdin, capture_output=True,
                           encoding="utf-8", cwd=cwd or self.work)
        if code is not None:
            self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout


class Shrink(Base):
    def log(self, n=3000):
        rnd = random.Random(4)
        lines = ["2026-12-30 10:%02d:%02d INFO request %d served in %d ms" % (i // 60 % 60, i % 60, i, rnd.randint(3, 90)) for i in range(n)]
        lines[1700] = "2026-12-30 10:28:20 ERROR payment 8812 refused: card expired"
        lines[2100] = "Traceback (most recent call last):\n  File \"pay.py\", line 88, in charge\n    raise CardError(code)\nCardError: expired_card"
        return "\n".join(lines)

    def test_log_keeps_the_problem_and_the_full_text(self):
        text = self.log()
        small, kind, before, after, key = shrink.shrink(text)
        self.assertEqual(kind, "log")
        self.assertLess(after, before * 0.1)
        for must in ("payment 8812 refused: card expired", 'File "pay.py", line 88', "CardError: expired_card"):
            self.assertIn(must, small)
        self.assertEqual(store.get_full(key), text)

    def test_every_kind_of_error_survives(self):
        rnd = random.Random(1)
        names = ["alpha", "bravo", "carbon", "delta", "ember", "falcon", "garnet", "harbor", "indigo", "jasper"]
        for seed in range(20):
            rnd.seed(seed)
            lines = ["step %d fine" % i for i in range(2000)]
            for n in names:
                lines[rnd.randrange(2000)] += " %s failed badly" % n
            text = "\n".join(lines)
            small = shrink.shrink(text)[0]
            for n in names:
                if n + " failed" in text:
                    self.assertIn(n + " failed", small)

    def test_good_news_is_not_a_problem(self):
        for l in ("0 errors", "no warnings", "failed: 0", "Failures: 0, Errors: 0"):
            self.assertFalse(shrink.is_bad(l), l)
        for l in ("1 error", "10 failed", "TypeError: x", "npm ERR! code 1", "ত্রুটি ঘটেছে"):
            self.assertTrue(shrink.is_bad(l), l)

    def test_json_rows_become_a_table_and_odd_rows_stay(self):
        rows = [{"id": i, "status": "active", "city": "Leeds", "score": 50 + i % 7, "owner": {"name": "n%d" % i}} for i in range(500)]
        rows[333]["status"] = "suspended"
        rows[400]["score"] = 99999
        small, kind, before, after, _ = shrink.shrink(json.dumps(rows))
        self.assertEqual(kind, "json")
        self.assertLess(after, before * 0.2)
        self.assertIn("suspended", small)
        self.assertIn("99999", small)
        self.assertIn("city=Leeds", small)
        self.assertIn("500 data", small)

    def test_small_table_loses_nothing(self):
        rows = [{"id": i, "status": "active", "description": "the same words", "value": i * 3} for i in range(40)]
        small = shrink.shrink(json.dumps(rows, indent=2))[0]
        self.assertNotIn("hidden", small)
        for i in range(40):
            self.assertIn("%d|%d|%d" % (i + 1, i, i * 3), small)

    def test_missing_and_null_are_not_the_same(self):
        rows = [{"a": i, "b": None if i % 2 else "x" * 30, "c": "long text here"} for i in range(60)]
        del rows[5]["b"]
        small = shrink.shrink(json.dumps(rows, indent=1))[0]
        self.assertIn("6|5|~", small)
        self.assertIn("4|3|null", small)

    def test_true_and_one_are_not_merged(self):
        rows = [{"n": i, "flag": True if i else 1, "t": "some more text to fill"} for i in range(80)]
        self.assertNotIn("flag=1", shrink.shrink(json.dumps(rows))[0])

    def test_csv_diff_search(self):
        text = "id,name,amount\n" + "\n".join("%d,shop,%d" % (i, 100 + i % 5) for i in range(900)) + "\n901,shop,7000000"
        small, kind, *_ = shrink.shrink(text)
        self.assertEqual(kind, "csv")
        self.assertIn("7000000", small)
        diff = "diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -1,60 +1,60 @@\n" + "\n".join(" same line %d in the file" % i for i in range(60)) + \
            "\n-old\n+new\ndiff --git a/package-lock.json b/package-lock.json\n--- a/package-lock.json\n+++ b/package-lock.json\n@@ -1 +1 @@\n" + "\n".join('+  "v%d": "1",' % i for i in range(300))
        small, kind, *_ = shrink.shrink(diff)
        self.assertEqual(kind, "diff")
        self.assertIn("-old\n+new", small)
        self.assertIn("+300 -0 lines hidden", small)
        hits = "\n".join("src/app/f%d.py:%d:    call_me(%d)" % (i % 9, i, i) for i in range(400))
        small, kind, *_ = shrink.shrink(hits)
        self.assertEqual(kind, "search")
        self.assertIn("400 hits in 9 files", small)

    def test_file_list_loses_nothing(self):
        names = ["app/%s/part%d/file%d.ts" % ("ab"[i % 2], i // 40, i) for i in range(300)]
        small, kind, before, after, _ = shrink.shrink("\n".join(names))
        self.assertEqual(kind, "paths")
        self.assertLess(after, before * 0.7)
        for i in range(300):
            self.assertIn("file%d.ts" % i, small)

    def test_code_and_prose_are_not_cut(self):
        code = (SKILL / "scripts/msaver/shrink.py").read_text(encoding="utf-8")
        self.assertEqual(shrink.shrink(code)[0], code)
        prose = "\n\n".join("Paragraph %d speaks about a thing that no other part has said, word %s." % (i, "x" * (i % 9)) for i in range(120))
        self.assertEqual(shrink.shrink(prose)[0], prose)

    def test_strange_input_never_breaks(self):
        rnd = random.Random(9)
        for text in ("", "\n" * 9000, "\x00\xff" * 4000, "[" * 9000, "{\"a\":" * 500, "অআ " * 3000, "x" * 90000,
                     "[1,2" * 3000, "\r" * 5000, "a,b,c\n" * 800, json.dumps([[1, {"a": None}]] * 500), json.dumps([{}] * 900),
                     "".join(chr(rnd.randrange(32, 3000)) for _ in range(9000))):
            for kind in ("auto", *shrink.KINDS):
                shrink.shrink(text, kind)

    def test_run_keeps_the_exit_code(self):
        out = self.saver("run", "--", sys.executable, "-c", "print('x ok\\n'*4000); print('ERROR lost'); raise SystemExit(3)", code=3)
        self.assertIn("ERROR lost", out)
        self.assertIn("[exit code 3]", out)
        self.assertLess(len(out), 2000)
        key = out.split(" get ")[1].split()[0]
        self.assertIn("ERROR lost", self.saver("get", key, "--grep", "error"))


class Notes(Base):
    def test_find_replace_forget(self):
        self.saver("note", "add", "Login uses magic links", "--text", "Passwords were dropped", "--kind", "decision")
        self.saver("note", "add", "Prices are stored in pence", "--files", "src/price.ts")
        self.assertTrue(self.saver("note", "find", "price").startswith("2 "))
        self.saver("note", "add", "Login uses passkeys", "--replaces", 1)
        found = self.saver("note", "find", "login")
        self.assertIn("passkeys", found)
        self.assertNotIn("magic", found)
        self.assertIn("replaced by 3", self.saver("note", "show", 1))
        self.saver("note", "forget", 1)
        self.assertNotIn("magic", (self.dir / "home/notes.jsonl").read_text(encoding="utf-8"))

    def test_bangla(self):
        self.saver("note", "add", "ভাড়া হিসাব পাউন্ডে রাখা হয়")
        self.saver("note", "add", "ড্রাইভার তালিকা সোমবার বদলায়")
        self.assertIn("ভাড়া", self.saver("note", "find", "ভাড়া"))
        self.assertNotIn("ড্রাইভার", self.saver("note", "find", "ভাড়া"))

    def test_projects_do_not_mix(self):
        self.saver("note", "add", "Uses blue buttons")
        other = self.dir / "other"
        other.mkdir()
        self.assertIn("No note fits", self.saver("note", "find", "buttons", cwd=other))
        self.assertIn("blue", self.saver("note", "find", "buttons", "--everywhere", cwd=other))

    def test_secrets_never_reach_the_disk(self):
        bad = ["sk-ant-" + "abcDEF123456" * 3, "ghp_" + "a1B2" * 9, "AKIA" + "ABCDEFGH12345678", "hunter2secret", "p4ssw0rd99"]
        self.saver("note", "add", "keys", "--text", "%s %s %s password=%s postgres://me:%s@db/x" % tuple(bad))
        disk = (self.dir / "home/notes.jsonl").read_text(encoding="utf-8")
        for b in bad:
            self.assertNotIn(b, disk)

    def test_many_at_once(self):
        ts = [threading.Thread(target=self.saver, args=("note", "add", "note number %d" % i)) for i in range(12)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        rows = store.notes()
        self.assertEqual(sorted(r["id"] for r in rows), list(range(1, 13)))


class Plan(Base):
    def test_plan(self):
        self.saver("plan", "new")
        p = self.work / "PLAN.md"
        p.write_text("# Shop\n## Goal\nSell tea\n## Facts\nnpm test\n## Phases\n- [x] P1 cart\n- [ ] P2 pay\n  - [ ] card form\n- [ ] P3 mail\n## Log\n", encoding="utf-8")
        now = self.saver("plan", "now")
        self.assertIn("NOW: P2 pay", now)
        self.assertIn("1 of 3 done", now)
        self.assertNotIn("P1", now)
        self.assertIn("NOW: P3 mail", self.saver("plan", "done", "card works"))
        self.assertIn("- P2: card works", p.read_text(encoding="utf-8"))
        self.assertIn("P3 mail", self.saver("brief"))


class Improve(Base):
    def skill(self, text="Do it.\n"):
        s = self.dir / "skills" / "tea"
        s.mkdir(parents=True)
        (s / "SKILL.md").write_text("---\nname: tea\ndescription: Make tea. Use when the user wants tea.\n---\n" + text, encoding="utf-8")
        return s

    def test_one_slip_is_not_a_rule(self):
        a = ("lesson", "add", "--skill", "tea", "--saw", "milk went in before the water", "--want", "water first, then milk")
        self.assertIn("wait (1 of 2)", self.saver(*a))
        self.assertIn("Seen before", self.saver("lesson", "add", "--skill", "tea", "--saw", "milk before the water again", "--want", "water first then milk"))
        self.assertIn("[ready]", self.saver("lesson", "list"))
        self.saver("lesson", "close", 1)
        self.assertIn("make a check", self.saver(*a))

    def test_the_user_counts_at_once(self):
        self.assertIn("[ready]", self.saver("lesson", "add", "--skill", "tea", "--saw", "too sweet", "--want", "no sugar", "--who", "user"))

    def test_change_needs_a_yes_and_can_be_undone(self):
        s = self.skill()
        self.saver("improve", "start", s)
        copy = self.dir / "home/staged/tea/SKILL.md"
        copy.write_text(copy.read_text(encoding="utf-8") + "Water first.\n", encoding="utf-8")
        self.assertIn("+Water first.", self.saver("improve", "diff", "tea"))
        self.saver("improve", "apply", "tea", code=2)
        self.assertNotIn("Water", (s / "SKILL.md").read_text(encoding="utf-8"))
        self.saver("improve", "apply", "tea", "--yes")
        self.assertIn("Water", (s / "SKILL.md").read_text(encoding="utf-8"))
        self.saver("improve", "undo", "tea")
        self.assertNotIn("Water", (s / "SKILL.md").read_text(encoding="utf-8"))
        self.assertEqual([p.name for p in s.parent.iterdir()], ["tea"])

    def test_faulty_or_outdated_copies_are_refused(self):
        s = self.skill()
        self.saver("improve", "start", s)
        copy = self.dir / "home/staged/tea/SKILL.md"
        copy.write_text("no block at all", encoding="utf-8")
        self.saver("improve", "apply", "tea", "--yes", code=1)
        self.saver("improve", "drop", "tea")
        self.saver("improve", "start", s)
        copy.write_text(copy.read_text(encoding="utf-8") + "A\n", encoding="utf-8")
        (s / "SKILL.md").write_text((s / "SKILL.md").read_text(encoding="utf-8") + "changed by hand\n", encoding="utf-8")
        self.saver("improve", "apply", "tea", "--yes", code=1)
        self.assertIn("changed by hand", (s / "SKILL.md").read_text(encoding="utf-8"))

    def test_names_cannot_leave_the_folder(self):
        for name in ("../x", "..", "a/b"):
            self.saver("improve", "drop", name, code=1)

    def test_check_finds_faults(self):
        s = self.skill("See `references/gone.md`.\n")
        (s / "x.py").write_text("def (", encoding="utf-8")
        bad, _ = improve.check(s)
        self.assertEqual(len(bad), 2)

    def test_this_skill_is_clean(self):
        bad, warn = improve.check(SKILL)
        self.assertEqual((bad, warn), ([], []))


class Outline(Base):
    def test_languages(self):
        js = "import {a} from 'b'\nexport function pay(x) {\n  const s = '}';\n  return s\n}\nclass Cart {\n  add(item) {\n    if (item) {\n      go()\n    }\n  }\n}\nexport const Row = ({x}) => {\n  return x\n}\n"
        out = outline.outline("a.js", js)
        for l in ("2-5 export function pay(x)", "6-12 class Cart", "7-11 add(item)", "13-15 export const Row"):
            self.assertIn(l, out)
        self.assertIn("go()", outline.show("a.js", js, "add"))
        self.assertIn("1-3 func Pay()", outline.outline("a.go", "func Pay() {\n  x()\n}\n"))
        self.assertIn("2-3 def b(self, *c)", outline.outline("a.py", "class A:\n    def b(self, *c):\n        return 1\n"))
        self.assertIn("1-4 # One", outline.outline("a.md", "# One\n```\n# not me\n```\n# Two\n"))
        self.assertIsNone(outline.outline("a.bin", "zzz"))


class Agents(Base):
    def test_hook_makes_big_output_small_and_keeps_the_rest(self):
        big = "\n".join("row %d fine" % i for i in range(5000)) + "\nERROR gone\n"
        ask = {"tool_name": "Bash", "tool_input": {"command": "npm test"}, "tool_response": {"stdout": big, "stderr": "e", "interrupted": False, "isImage": False}}
        out = json.loads(self.saver("hook", "after", stdin=json.dumps(ask)))["hookSpecificOutput"]["updatedToolOutput"]
        self.assertIn("ERROR gone", out["stdout"])
        self.assertEqual(out["stderr"], "e")
        self.assertLess(len(out["stdout"]), 3000)
        for cmd in ("cat big.txt", "cd x && sed -n 1,9p f", "git show HEAD:f"):
            ask["tool_input"]["command"] = cmd
            self.assertEqual(self.saver("hook", "after", stdin=json.dumps(ask)), "")

    def test_hook_is_silent_when_lost(self):
        for text in ("", "nonsense", "[]", "{\"tool_name\":\"Bash\"}"):
            self.assertEqual(self.saver("hook", "after", stdin=text), "")
            self.saver("hook", "start", stdin=text)

    def test_start_hook(self):
        self.saver("note", "add", "Tea is sold by weight")
        out = json.loads(self.saver("hook", "start", stdin=json.dumps({"cwd": str(self.work)})))
        self.assertIn("Tea is sold", out["hookSpecificOutput"]["additionalContext"])

    def test_mcp(self):
        def ask(i, method, **p):
            return json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": p})
        lines = [ask(1, "initialize", protocolVersion="2025-06-18"), json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                 ask(2, "tools/list"), ask(3, "tools/call", name="note_add", arguments={"title": "চা বিক্রি"}),
                 ask(4, "tools/call", name="note_find", arguments={"query": "চা"}), ask(5, "tools/call", name="nope", arguments={}), ask(6, "zzz")]
        r = [json.loads(l) for l in self.saver("mcp", stdin="\n".join(lines) + "\n").splitlines()]
        self.assertEqual([x["id"] for x in r], [1, 2, 3, 4, 5, 6])
        self.assertEqual(len(r[1]["result"]["tools"]), 9)
        self.assertIn("চা বিক্রি", r[3]["result"]["content"][0]["text"])
        self.assertTrue(r[4]["result"]["isError"])
        self.assertIn("error", r[5])

    def test_models(self):
        self.saver("model", "set", "small:light,mid:middle,big:strong")
        self.assertEqual(self.saver("model", "pick", "light").strip(), "small")
        self.saver("model", "out", "small", "--hours", 2)
        self.assertEqual(self.saver("model", "pick", "light").strip(), "mid")
        self.saver("model", "out", "big")
        self.assertIn("weaker than needed", self.saver("model", "pick", "strong"))

    def test_setup_reads_only(self):
        (self.work / "package.json").write_text('{"dependencies":{"next":"1","stripe":"1"},"devDependencies":{"prettier":"3"},"scripts":{"test":"vitest"}}')
        (self.work / ".env").write_text("A=1")
        before = sorted(p.name for p in self.work.iterdir())
        out = self.saver("setup", "scan")
        for w in ("prettier", ".env", "security-reviewer", "Playwright", "PLAN.md"):
            self.assertIn(w, out)
        self.assertEqual(before, sorted(p.name for p in self.work.iterdir()))

    def test_versions_agree(self):
        v = subprocess.run([sys.executable, str(SAVER), "--version"], capture_output=True, text=True).stdout.strip()
        for f in (".claude-plugin/plugin.json", ".minimax-plugin/plugin.json", ".codex-plugin/plugin.json", "gemini-extension.json", "skills/%s/_meta.json" % SKILL.name):
            self.assertEqual(json.loads((ROOT / f).read_text(encoding="utf-8"))["version"], v, f)


if __name__ == "__main__":
    unittest.main()
