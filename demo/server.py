"""The page in the film. Everything on it is a real run of saver.py on an invented project.

  python demo/server.py        then open http://localhost:4177
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
NAME = "mash-ai-token-saver-and-skill-improvement"
SAVER = ROOT / "skills" / NAME / "scripts" / "saver.py"
sys.path.insert(0, str(SAVER.parent))
sys.path.insert(0, str(ROOT / "tests"))
BOX = Path(tempfile.mkdtemp(prefix="tea-"))
os.environ["MASH_SAVER_HOME"] = str(BOX / "home")
import bench  # noqa: E402
os.environ["MASH_SAVER_HOME"] = str(BOX / "home")
from msaver import store  # noqa: E402

SHOP, SKILL = BOX / "tea-shop", BOX / "skills" / "invoice-maker"


def saver(*args, ok=(0,)):
    r = subprocess.run([sys.executable, str(SAVER), *map(str, args)], cwd=SHOP, capture_output=True, encoding="utf-8")
    if r.returncode not in ok:
        raise RuntimeError(r.stdout + r.stderr)
    return r.stdout.strip()


def fresh():
    shutil.rmtree(BOX, ignore_errors=True)
    SHOP.mkdir(parents=True)
    SKILL.mkdir(parents=True)
    log, _ = bench.test_run()
    (SHOP / "tests.log").write_text(log, encoding="utf-8")
    (SHOP / "PLAN.md").write_text("# Tea shop PLAN\n## Goal\nSell tea online\n## Phases\n- [x] P1 product pages\n- [x] P2 cart\n- [ ] P3 card payment, done when a test order is paid\n- [ ] P4 order mails\n## Log\n", encoding="utf-8")
    saver("note", "add", "Prices are kept in pence, never in pounds", "--kind", "decision")
    saver("note", "add", "Test cards only work in sandbox mode", "--kind", "warning")
    (SKILL / "SKILL.md").write_text("---\nname: invoice-maker\ndescription: Make invoices. Use when the user asks for an invoice.\n---\n# Invoice maker\n1. Read the order.\n2. Export the PDF.\n3. Work out the VAT.\n4. Send it to the user.\n", encoding="utf-8")


def do(step):
    if step == "raw":
        fresh()
        text = (SHOP / "tests.log").read_text(encoding="utf-8")
        return {"text": bench.shrink.clean(text), "tokens": store.tokens(text)}
    if step == "small":
        text = saver("shrink", "tests.log")
        body, _, foot = text.rpartition("\n[saver:")
        return {"text": body, "tokens": store.tokens(text)}
    if step == "brief":
        return {"text": saver("brief")}
    if step == "lesson1":
        fresh()
        return {"text": saver("lesson", "add", "--skill", "invoice-maker", "--saw", "PDF exported before the VAT", "--want", "VAT first, then the PDF")}
    if step == "lesson2":
        return {"text": saver("lesson", "add", "--skill", "invoice-maker", "--saw", "PDF exported before the VAT again", "--want", "VAT first, then the PDF")}
    if step == "diff":
        saver("improve", "start", SKILL)
        copy = BOX / "home" / "staged" / "invoice-maker" / "SKILL.md"
        copy.write_text(copy.read_text(encoding="utf-8").replace("2. Export the PDF.\n3. Work out the VAT.", "2. Work out the VAT.\n3. Export the PDF."), encoding="utf-8")
        return {"text": saver("improve", "diff", "invoice-maker")}
    if step == "apply":
        saver("improve", "apply", "invoice-maker", "--yes", "--lessons", "1")
    elif step == "undo":
        saver("improve", "undo", "invoice-maker")
    else:
        raise RuntimeError("no such step")
    return {"text": (SKILL / "SKILL.md").read_text(encoding="utf-8").split("---\n")[-1].strip()}


class Web(BaseHTTPRequestHandler):
    def send(self, body, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/#save", "/#learn"):
            self.send((HERE / "index.html").read_bytes(), "text/html")
        else:
            self.send_error(404)

    def do_POST(self):
        try:
            self.send(json.dumps(do(self.path.rsplit("/", 1)[-1]), ensure_ascii=False).encode(), "application/json")
        except RuntimeError as e:
            self.send_error(500, str(e)[:80].replace("\n", " "))

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    fresh()
    print("http://localhost:4177", flush=True)
    try:
        ThreadingHTTPServer(("127.0.0.1", 4177), Web).serve_forever()
    finally:
        shutil.rmtree(BOX, ignore_errors=True)
