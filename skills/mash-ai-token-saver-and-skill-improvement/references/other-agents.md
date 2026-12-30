# In other agents

The skill is a plain folder with a SKILL.md. Copy the whole folder.

| Agent | Folder |
|---|---|
| Claude Code | `~/.claude/skills/` (or the plugin, which adds the hooks) |
| MiniMax Code | `~/.agents/skills/` (it also reads `~/.claude/skills/`) |
| Codex | `~/.agents/skills/` or `~/.codex/skills/` |
| Gemini CLI | `~/.gemini/skills/`, or install the repo as an extension |
| Cursor | `~/.cursor/skills/` |
| OpenCode | `~/.config/opencode/skills/` |
| Any other | its skills folder, or paste SKILL.md into its rules file |

All agents on one computer share `~/.mash-saver`, so a note made in Claude is found in MiniMax.

## Apps without a terminal (MCP)

Add this to the MCP settings, with the real path. On Windows write `python` and use `\\` in the path.

```json
{
  "mcpServers": {
    "mash-ai-token-saver": {
      "command": "python3",
      "args": ["/PATH/TO/mash-ai-token-saver-and-skill-improvement/scripts/saver.py", "mcp"]
    }
  }
}
```

It gives nine tools: shrink, get_full, file_map, note_add, note_find, note_show, lesson_add, lesson_list, brief. Changing a skill is left out on purpose: that needs a person who looks at the difference.

## Hooks (Claude Code plugin)

| Hook | Does |
|---|---|
| Session start | prints `brief`, at most about 500 tokens, nothing when there is nothing |
| After a shell command | output over about 2,000 tokens is made small. Not for `cat`, `sed`, `head` and other commands that read a file, because the agent may need the exact text |

Both stay silent if anything goes wrong. Off: environment variable `MASH_SAVER=off`.

## What is stored

Everything is in `~/.mash-saver`, as text you can open: `notes.jsonl`, `lessons.jsonl`, `savings.jsonl`, `ladder.json`, `full/` (complete outputs, deleted after 7 days), `staged/` and `backups/` (skill changes). Things that look like keys and passwords are taken out of notes and lessons. The outputs in `full/` are complete, so they can hold what the command printed. No network is used.
