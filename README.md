![Fewer tokens. Better skills. Shrink, remember, learn](docs/signs/banner.jpg)

# MASH AI Token Saver and Skill Improvement

**`/mash-ai-token-saver-and-skill-improvement`** makes an AI agent waste less and learn more. Long output becomes short and every kind of error stays. The next chat knows where the last one stopped. A skill that goes wrong gets better, but only after your yes.

Version 1.0.0. For Claude, MiniMax, Codex, Gemini, Cursor and other agents that read SKILL.md. Python only, nothing leaves your computer.

<!-- film:start -->
## Watch it

[![Noise goes. Errors stay. Click to watch the film](docs/glass-1.webp)](docs/glass-film.mp4)

**[Play the film with music](docs/glass-film.mp4)**, 40 seconds. The screen in it is real: every click runs the tool on an invented tea shop project (`demo/`).

| | |
|---|---|
| ![A click makes the output of 600 tests small](docs/glass-2.webp) | ![A click shows where the project stopped](docs/glass-3.webp) |
| **Noise goes, errors stay**<br>600 tests, one failed. Only that one matters. | **The next chat knows**<br>The open phase and the notes, on one page. |
| ![A mistake is noted twice, then the skill is changed after a yes](docs/glass-4.webp) | ![From a mistake to a better skill](docs/signs/learn.jpg) |
| **It learns, you decide**<br>Two times wrong, one change, your yes. | **Always a way back**<br>Every change has a backup and an undo. |
<!-- film:end -->

![What it does: shrink, map, remember, choose, learn, look](docs/signs/does.jpg)

## Download first

| Get this | Why |
|---|---|
| [Python 3.9 or newer](https://www.python.org/downloads/) | runs the tool. On Windows tick "Add python.exe to PATH" |
| [Git](https://git-scm.com/downloads) | copies this repo. Or use the green **Code** button, then **Download ZIP** |

There is nothing else to install.

## Install

![Works in Claude, MiniMax, Codex, Gemini, Cursor and others](docs/signs/agents.jpg)

**Claude Code, as a plugin (with the automatic part):**

```
/plugin install mash-ai-token-saver-and-skill-improvement --marketplace kdbn121/mash-ai-token-saver-and-skill-improvement
```

**MiniMax, Claude, Codex, Gemini, Cursor, OpenCode, as a skill:**

```
git clone https://github.com/kdbn121/mash-ai-token-saver-and-skill-improvement
cd mash-ai-token-saver-and-skill-improvement
python install.py
```

It copies the skill into every agent it finds on your computer. Only one: `python install.py minimax`. Away again: `python install.py --remove`.

**Claude app and MiniMax as an upload:** take the ready file from [downloads](downloads): `.skill` or `.plugin` for Claude, `minimax` zip for the MiniMax plugin. MiniMax plugins also get the nine MCP tools.

**Gemini CLI:** `gemini extensions install https://github.com/kdbn121/mash-ai-token-saver-and-skill-improvement`

**An app without a terminal:** use the MCP server, see [other agents](skills/mash-ai-token-saver-and-skill-improvement/references/other-agents.md).

Then open a new chat and type `/mash-ai-token-saver-and-skill-improvement`.

## Use

Say it in your own words:

| You say | What happens |
|---|---|
| "Run my tests, save tokens" | You and the AI see the failures and the totals |
| "Where did we stop?" | The open phase and the newest notes |
| "Remember: prices are in pence" | A note, found again in every later chat of this project |
| "This skill did it wrong again" | The mistake is counted. With enough proof you get a change to look at |
| "What does this project need?" | At most two tips of each kind, each with its reason |
| "What do my skills cost?" | Tokens used by your skill list before you type a word, and doubles |

Or in the terminal, with `S` for `python skills/mash-ai-token-saver-and-skill-improvement/scripts/saver.py`:

| Command | Does |
|---|---|
| `S run -- npm test` | runs it, shows a short result, keeps the exit code |
| `S shrink big.log` | makes a file or piped text short |
| `S get KEY --grep refused` | finds a line in the hidden part |
| `S outline app.ts` / `S outline app.ts pay` | map of a file / one function |
| `S note add`, `find`, `show`, `list`, `forget` | notes for later chats |
| `S plan new`, `now`, `done` | PLAN.md, one phase at a time |
| `S lesson add`, `list` | what went wrong with a skill |
| `S improve start`, `diff`, `apply`, `undo` | change a skill safely |
| `S check FOLDER` | faults in a skill |
| `S setup scan`, `S setup cost` | tips for a project, cost of your skills |
| `S model set`, `pick`, `out` | cheapest model that can do the step |
| `S stats` | what was saved |

## Nothing is lost

![The full text is kept, the short text is shown, any hidden line can be fetched](docs/signs/shrink.jpg)

- The first two of every kind of problem line stay word for word, with the lines around them. Repeats are counted.
- What is hidden is written there: how many lines, which ones, what kind.
- Code and prose are never cut. When there is nothing to gain, the text goes through as it is.
- In the plugin, commands that read a file (`cat`, `sed`, `head`) are left alone, because the agent may need the exact words.

## Measured

![98% on a test run, 98% on a server log, 96% on an API answer, 87% on a code search, 0% on source code](docs/signs/numbers.jpg)

| Sample | Before | After | Saved | Hidden facts still there |
|---|---:|---:|---:|---:|
| Server log, 1,500 lines | 53,022 | 979 | 98% | 2 of 2 |
| Test run, 600 tests | 12,037 | 257 | 98% | 3 of 3 |
| API answer, 400 records | 35,978 | 1,437 | 96% | 3 of 3 |
| Code search, 700 hits | 15,405 | 1,972 | 87% | 1 of 1 |
| Git diff with a lock file | 18,526 | 866 | 95% | 3 of 3 |
| CSV, 900 rows | 13,294 | 1,447 | 89% | 2 of 2 |
| Bangla log, 500 lines | 9,001 | 386 | 96% | 1 of 1 |
| Source code | not cut | not cut | 0% | all |

Tokens counted with the o200k tokenizer. Check it: `npm i gpt-tokenizer` and `python tests/bench.py`. These samples are generated and repeat a lot, so they are the good case. A whole chat also holds your questions, code and answers, so there the saving is smaller. `S stats` shows your own numbers, as estimates.

## Limits

- It is as good as its rules. A problem that is written without any usual word for a problem can land in the hidden part. That is why the full text is kept.
- The automatic part works in Claude Code. In other agents the skill tells the agent to use the tool.
- It advises which model to use. It cannot switch models or give you more quota.
- A skill inside somebody else's app or plugin cannot be changed on disk. You get the finished copy to upload.

## Private

Everything is in the folder `.mash-saver` in your home folder, as text you can open and delete. No network, no account, no tracking. Things that look like keys and passwords are taken out of notes and lessons. Complete outputs are kept for 7 days and hold whatever the command printed. Switch the hooks off with the environment variable `MASH_SAVER=off`.

## In this repo

| Folder | Holds |
|---|---|
| `skills/` | the skill, the only part an agent needs |
| `hooks/`, `.claude-plugin/`, `.minimax-plugin/`, `.codex-plugin/` | plugin files |
| `downloads/` | ready files to upload, made by `python tools/pack.py` |
| `demo/` | the page in the film: `python demo/server.py`, then `http://localhost:4177` |
| `tests/` | `python -m unittest discover -s tests` and the measurement |

## Licence

[MIT](LICENSE) 2026 MASHWOOD CREATIONS.

<!-- sign:start -->
![MASHWOOD CREATIONS, in fire coloured glass over broken blue glass](docs/signs/signature.jpg)

The glass film and signs on this page are made with [`mash-tube-glass-effect-promo`](https://github.com/kdbn121/mash-mighty/tree/main/skills/mash-tube-glass-effect-promo).
<!-- sign:end -->
