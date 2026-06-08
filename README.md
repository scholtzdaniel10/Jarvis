# Jarvis

A personal AI operations partner that runs locally inside Claude Code. Natural language in, a structured machine command out, real actions on local files.

## How it works

```
natural language ──▶ INTERPRETER ──▶ ⟦ command ⟧ ──▶ DISPATCHER ──▶ action
   "remind me to        (parse)      machine form     (execute)     tasks.md
    renew the domain                                                 written
    friday"
```

- **Interpreter** — `parse(text)` resolves any utterance to one canonical intent + args + safety class.
- **Dispatcher** — `execute(command)` performs the action against the real files in this folder.
- **Safety classes** — `read-only`, `local-write`, `draft-only`, `confirm`, `forbidden-without-confirm`. Anything that sends mail, touches the calendar, or deletes requires explicit confirmation; deletion needs the literal word "delete".

## Run it

```bash
python jarvis.py "remind me to renew the domain friday"   # one-shot
python jarvis.py                                           # interactive REPL
python jarvis.py serve                                     # web UI at http://localhost:8765
```

Open `ja.html` via the served URL for the chat front-end.

## Commands

13 intents: `brief`, `triage`, `task.add/done/list/archive`, `draft`, `memory.save/update`, `recall`, `calendar.suggest`, `send`, `delete`, plus `unknown` (asks rather than guesses). Full grammar in [commands.md](commands.md).

## Files

| Path | Purpose |
|------|---------|
| `jarvis.py` | Interpreter + dispatcher + CLI/REPL/server |
| `ja.html` | Web front-end |
| `commands.md` | Command grammar (the machine language) |
| `CLAUDE.md` | Operating manual for the agent |
| `memory/` | Durable facts and people |
| `tasks.md` | Active + completed task list |
| `drafts/` | Email/message drafts (never auto-sent) |
| `briefings/` | Daily briefings + task archives |

## Connectors

Gmail and Google Calendar are not wired in. Until they are, `brief` and `triage` run partial (tasks + follow-ups only) and say so.

## Stack

Python 3 standard library only — no dependencies. Tested on Python 3.13, Windows.
