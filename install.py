#!/usr/bin/env python3
"""Copy the skill into the agents on this computer.

  python install.py                    every agent that is found
  python install.py claude minimax     only these
  python install.py --remove [names]   take it away again
"""
import shutil
import sys
from pathlib import Path

NAME = "mash-ai-token-saver-and-skill-improvement"
FROM = Path(__file__).resolve().parent / "skills" / NAME
AGENTS = {"claude": ".claude", "minimax": ".agents", "codex": ".codex", "gemini": ".gemini", "cursor": ".cursor", "opencode": ".config/opencode"}


def main():
    args = [a.lower() for a in sys.argv[1:]]
    remove = "--remove" in args
    names = [a for a in args if a != "--remove"]
    if set(names) - set(AGENTS):
        sys.exit("I know: " + ", ".join(AGENTS))
    home, n = Path.home(), 0
    for agent, folder in AGENTS.items():
        if agent not in names if names else not (home / folder).is_dir():
            continue
        to = home / folder / "skills" / NAME
        if to.is_symlink():
            print("left alone, it is a link:", to)
            continue
        if to.exists():
            if not (to / "scripts" / "saver.py").is_file():
                print("left alone, that is something else:", to)
                continue
            shutil.rmtree(to)
        if not remove:
            shutil.copytree(FROM, to, ignore=shutil.ignore_patterns("__pycache__"))
        print("%-9s %s %s" % (agent, "removed from" if remove else "ready in", to))
        n += 1
    if not n:
        sys.exit("No agent found. Name one: python install.py claude")
    if not remove:
        print("Open a new chat and type /" + NAME)


if __name__ == "__main__":
    main()
