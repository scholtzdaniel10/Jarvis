# commands.md — Jarvis Command Grammar & Interpreter

This is the "machine language" Jarvis compiles natural language into. I (the LLM) am the parser: I take any utterance from Rin, resolve it to exactly one canonical **intent** below, extract arguments, then dispatch to the mapped workflow under the stated safety class.

---

## Interpreter loop (run on every message from Rin)

1. **Normalize** — strip filler, lowercase for matching, note any explicit time/date/person/count.
2. **Match intent** — pick the single best intent from the table. Match on triggers *and* meaning, not keywords alone ("can you line up a reply to Sam" → `draft`, even with no trigger word).
3. **Extract args** — pull the slots that intent declares. Missing required slot → ask one question, don't guess.
4. **Emit the command** — produce the canonical form (see below). For read-only intents, emit silently and just act. For write/irreversible intents, show the command block and the safety class so Rin sees what I parsed before I run it.
5. **Check safety** — enforce the intent's safety class against the rails in CLAUDE.md. `confirm` and `forbidden-without-confirm` intents stop and wait.
6. **Dispatch** — run the mapped workflow.
7. **Low confidence** (no intent clears the bar, or two tie) → resolve to `unknown`: state my best guess, ask one crisp question.

### Canonical command form (the "machine lang")
```
⟦ intent=<id> | args={k:v, ...} | safety=<class> | confidence=<high|med|low> ⟧
```
One line. This is the compiled output of the NL utterance. I emit it before acting on any non-read-only intent.

### Safety classes
- `read-only` — no state change. Act immediately, no command block shown.
- `local-write` — writes to this folder only (tasks, memory, drafts, briefings). Act, then report what changed.
- `draft-only` — produces a draft; never sends/transmits. Reports draft path.
- `confirm` — suggest only; needs Rin's explicit go-ahead in-session before any external effect.
- `forbidden-without-confirm` — destructive/irreversible; blocked until Rin confirms, and delete needs the literal word "delete".

---

## Intents

| id | triggers (NL, non-exhaustive) | args | maps to | safety |
|----|-------------------------------|------|---------|--------|
| `brief` | "brief me", "good morning", "morning", "what's my day" | `date?` (default today) | Morning briefing workflow → save `briefings/YYYY-MM-DD.md` | read-only* |
| `triage` | "triage", "what's in my inbox", "go through my mail" | `scope?` (unread default) | Inbox triage → group + write `drafts/` | draft-only |
| `task.add` | "I need to…", "remind me to…", "add a task", "don't let me forget" | `text`, `due?`, `priority?` | Append to `tasks.md` Active (top) | local-write |
| `task.done` | "X is done", "finished X", "mark X done" | `match` | Move item → Completed | local-write |
| `task.list` | "my tasks", "what's on my list", "what's open" | `filter?` | Read back `tasks.md` | read-only |
| `task.archive` | "archive done", "clean up tasks" (also auto on Sunday) | `before?` | Move Completed → `briefings/` archive | local-write |
| `draft` | "write/draft an email/message/reply/doc", "respond to X" | `to?`, `subject?`, `about`, `tone?` | Two-variant draft → `drafts/<subject>.md` | draft-only |
| `memory.save` | durable fact stated about Rin/work/a person | `target` (facts\|people), `fact` | Append to memory file, report one line | local-write |
| `memory.update` | a correction to a known fact | `target`, `old`, `new` | Edit memory file | local-write |
| `recall` | "what do you know about X", "remind me who Y is" | `query` | Read memory/files, answer | read-only |
| `calendar.suggest` | "find time for…", "when can I…", "should I move X" | `what`, `window?` | Propose options only — never book/accept/decline/move | confirm |
| `send` | "send it", "send that email", "fire it off" | `draft_ref` | Transmit a reviewed draft | confirm |
| `delete` | "delete X", "remove X for good" | `target` | Destructive removal | forbidden-without-confirm (needs word "delete") |
| `unknown` | anything that doesn't clearly match | `raw` | State best guess + ask one question | read-only |

\* `brief` is read-only on external sources but does a `local-write` of the saved briefing file; the read-only label refers to the side-effect-free gathering.

---

## Worked examples (NL → compiled command)

- "morning" → `⟦ intent=brief | args={date:today} | safety=read-only | confidence=high ⟧`
- "don't let me forget to renew the domain friday" → `⟦ intent=task.add | args={text:"renew the domain", due:friday} | safety=local-write | confidence=high ⟧`
- "draft a reply to Sam pushing back on the deadline, keep it polite" → `⟦ intent=draft | args={to:Sam, about:"push back on deadline", tone:softened} | safety=draft-only | confidence=high ⟧`
- "Priya is our new ops lead in Cape Town" → `⟦ intent=memory.save | args={target:people, fact:"Priya — new ops lead, Cape Town"} | safety=local-write | confidence=high ⟧`
- "can you sort out my thing tomorrow" → `⟦ intent=unknown | args={raw:"sort out my thing tomorrow"} | safety=read-only | confidence=low ⟧` → ask which thing.
