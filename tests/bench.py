"""Measure the shrinker. Real token counts when node and gpt-tokenizer are there, else estimates.

  npm i gpt-tokenizer && python tests/bench.py
The samples are generated (seed 7), so everybody gets the same numbers. Every sample hides facts that must survive.
"""
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills/mash-ai-token-saver-and-skill-improvement/scripts"))
os.environ["MASH_SAVER_HOME"] = tempfile.mkdtemp()
from msaver import shrink, store  # noqa: E402

R = random.Random(7)
W = "order cart user price stock mail login image route cache queue report invoice driver booking".split()


def server_log():
    l = ["2026-12-30T09:%02d:%02d.%03dZ INFO  [web-%d] GET /api/%s/%d 200 %dms" % (i // 60 % 60, i % 60, R.randrange(999), R.randrange(4), R.choice(W), R.randrange(9999), R.randrange(4, 240)) for i in range(1500)]
    l[640] = "2026-12-30T09:10:40.112Z ERROR [web-2] payment gateway refused order 7714: insufficient_funds"
    l[991] = "2026-12-30T09:16:31.004Z FATAL [db] connection pool exhausted (max 20)"
    return "\n".join(l), ["order 7714: insufficient_funds", "connection pool exhausted (max 20)"]


def test_run():
    l = ["\x1b[32m  ✓\x1b[0m %s %s handles case %d (%d ms)" % (R.choice(W), R.choice(W), i, R.randrange(1, 40)) for i in range(600)]
    l[377] = "  ✗ cart total rounds down\n    AssertionError: expected 19.99 but got 19.98\n      at total (src/cart.ts:88:12)"
    return "\n".join(l + ["", "Tests: 1 failed, 599 passed, 600 total", "Time: 14.2 s"]), ["expected 19.99 but got 19.98", "src/cart.ts:88:12", "1 failed, 599 passed"]


def api_json():
    rows = [{"id": 5000 + i, "type": "booking", "status": "confirmed", "currency": "GBP", "amount": round(R.uniform(8, 60), 2),
             "customer": {"id": R.randrange(9000), "tier": "standard"}, "notes": None, "created_at": "2026-12-%02dT10:00:00Z" % R.randrange(1, 29)} for i in range(400)]
    rows[212]["status"] = "disputed"
    rows[305]["amount"] = 9480.0
    return json.dumps({"ok": True, "total": 400, "data": rows}, indent=2), ["disputed", "9480.0", "GBP"]


def search_hits():
    l = ["src/%s/%s_%s.py:%d:        result = %s_service.load(%s_id, retry=%d)" % (R.choice(W), R.choice(W), R.choice(W), R.randrange(1, 900), R.choice(W), R.choice(W), R.randrange(9)) for _ in range(700)]
    return "\n".join(sorted(l)), ["700 hits"]


def big_diff():
    out = []
    for f in range(12):
        out += ["diff --git a/src/%s%d.ts b/src/%s%d.ts" % (W[f], f, W[f], f), "index 1a2b3c..4d5e6f 100644", "--- a/src/%s%d.ts" % (W[f], f), "+++ b/src/%s%d.ts" % (W[f], f), "@@ -10,40 +10,40 @@"]
        out += ["   const %s%d = load(%d)" % (R.choice(W), i, i) for i in range(18)] + ["-  return old%d" % f, "+  return new%d" % f] + ["   use(%s%d)" % (R.choice(W), i) for i in range(18)]
    out += ["diff --git a/package-lock.json b/package-lock.json", "--- a/package-lock.json", "+++ b/package-lock.json", "@@ -1,900 +1,900 @@"]
    out += ['%s      "integrity": "sha512-%032x",' % (R.choice("+-"), R.getrandbits(128)) for _ in range(500)]
    return "\n".join(out), ["-  return old11", "+  return new11", "-  return old0"]


def table_csv():
    l = ["driver,town,trips,rating,status"] + ["D%04d,%s,%d,4.%d,active" % (i, R.choice(["Leeds", "Hyde", "Bury", "Bolton"]), R.randrange(10, 90), R.randrange(5, 9)) for i in range(900)]
    l[450] = "D0449,Hyde,2100,4.8,active"
    l[700] = "D0699,Bury,31,4.6,blocked"
    return "\n".join(l), ["2100", "blocked"]


def bangla_log():
    l = ["১০:%02d তথ্য: গ্রাহক %d এর অর্ডার পাঠানো হয়েছে" % (i % 60, i) for i in range(500)]
    l[260] = "১০:২০ ত্রুটি: পেমেন্ট ব্যর্থ, গ্রাহক ২৬০"
    return "\n".join(l), ["ত্রুটি: পেমেন্ট ব্যর্থ, গ্রাহক ২৬০"]


def source_code():
    return Path(shrink.__file__).read_text(encoding="utf-8"), ["def shrink("]


def count(texts):
    js = "const {encode}=require('gpt-tokenizer/encoding/o200k_base');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>console.log(JSON.stringify(JSON.parse(s).map(t=>encode(t,{allowedSpecial:'all'}).length))))"
    try:
        r = subprocess.run(["node", "-e", js], input=json.dumps(texts), capture_output=True, encoding="utf-8", timeout=120)
        if r.returncode == 0:
            return json.loads(r.stdout), "o200k tokenizer"
    except (OSError, subprocess.SubprocessError):
        pass
    return [store.tokens(t) for t in texts], "estimate"


def main():
    cases = [("Server log, 1,500 lines", server_log), ("Test run, 600 tests", test_run), ("API answer, 400 records", api_json), ("Code search, 700 hits", search_hits),
             ("Git diff with a lock file", big_diff), ("CSV, 900 rows", table_csv), ("Bangla log, 500 lines", bangla_log), ("Source code", source_code)]
    data = [(n, *f()) for n, f in cases]
    small = [shrink.shrink(t, note=False)[0] for _, t, _ in data]
    n, how = count([x for (_, t, _), s in zip(data, small) for x in (t, s)])
    print("Counted with:", how)
    print("| Sample | Before | After | Saved | Facts kept |\n|---|---:|---:|---:|---:|")
    lost = 0
    for i, ((name, text, must), s) in enumerate(zip(data, small)):
        kept = sum(m in s for m in must)
        lost += len(must) - kept
        b, a = n[2 * i], n[2 * i + 1]
        print("| %s | %s | %s | %d%% | %d of %d |" % (name, format(b, ","), format(a, ","), round(100 * (b - a) / b), kept, len(must)))
        if "-v" in sys.argv:
            print("   estimate %d / %d" % (store.tokens(text), store.tokens(s)))
    return 1 if lost else 0


if __name__ == "__main__":
    sys.exit(main())
