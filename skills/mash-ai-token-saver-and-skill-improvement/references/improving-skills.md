# Improving skills

Read this before you edit a staged copy or write a new skill.

## Is it a lesson?

| What happened | Where it goes |
|---|---|
| The skill says something wrong or old | lesson, quote the line in `--proof` |
| The skill is silent about a case that will come again | lesson |
| The skill has the rule and it was broken | lesson, and think of a check, not of louder words |
| The user likes it shorter, blue, in Bangla | a preference: the app's memory |
| This project uses port 4141 | a note |
| The internet was down | nothing |

Good: `--saw "exported the PDF before the page numbers were measured" --want "measure page numbers first, then export"`.
Bad: `--saw "PDF was wrong" --want "do better"`. Nobody can act on that.

## Editing

1. Find the line that led to the mistake. Change that line. A new rule far away from the old one makes two rules that disagree.
2. Say what to do, and why in half a sentence. An agent that knows the reason gets the next case right too.
3. Ask what can go. A step nobody follows, a warning about a fault that is fixed, the same thing said twice.
4. Keep SKILL.md under about 5,000 tokens. Tables, long examples and rare cases go to `references/`, with one line that says when to open them.
5. Things a computer can check belong in a script, not in a sentence.
6. The `description` decides when the skill is used. Skill not picked when it should be: add the words the user really said. Picked too often: say what it is not for.
7. No names, keys, client data or private folders in a skill that others will get.

## Trying it

- Take the request that went wrong and run it again with the copy.
- Take one request that always went well and run that too.
- Both good: ask for the yes. A lesson is only closed when the case that caused it works.

## A new skill

Same work three times, with clear input and output. Make a folder with a SKILL.md:

```
---
name: small-letters-and-hyphens
description: "What it does. Use when ... or when the user says '...', '...'."
---
# Title
Steps in order, each with how you know it worked.
```

Then `check FOLDER`, one real run, and show it to the user before it is installed.
