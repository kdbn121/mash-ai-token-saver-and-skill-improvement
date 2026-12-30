"""Make the files for the downloads folder: python tools/pack.py"""
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "mash-ai-token-saver-and-skill-improvement"
SKILL = ROOT / "skills" / NAME


def pack(out, items):
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path, name in items:
            for p in sorted(path.rglob("*")) if path.is_dir() else [path]:
                if p.is_file() and "__pycache__" not in p.parts:
                    z.write(p, name + ("/" + p.relative_to(path).as_posix() if path.is_dir() else ""))
    print("%-70s %4d KB" % (out.relative_to(ROOT), out.stat().st_size // 1024))


def main():
    dist = ROOT / "downloads"
    dist.mkdir(exist_ok=True)
    for old in dist.iterdir():
        old.unlink()
    v = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
    skill = (SKILL, "skills/" + NAME)
    text = [(ROOT / "README.md", "README.md"), (ROOT / "LICENSE", "LICENSE")]
    pack(dist / ("%s-v%s.skill" % (NAME, v)), [(SKILL, NAME)])
    pack(dist / ("%s-v%s.plugin" % (NAME, v)), [(ROOT / ".claude-plugin/plugin.json", ".claude-plugin/plugin.json"), (ROOT / ".claude-plugin/icon.png", ".claude-plugin/icon.png"),
                                               (ROOT / "hooks", "hooks"), skill, *text])
    pack(dist / ("%s-minimax-v%s.zip" % (NAME, v)), [(ROOT / ".minimax-plugin", ".minimax-plugin"), (ROOT / "icon.png", "icon.png"), (ROOT / "saver.mcp.json", "saver.mcp.json"), skill, *text])


if __name__ == "__main__":
    main()
