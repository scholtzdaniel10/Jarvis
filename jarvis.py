#!/usr/bin/env python3
"""
Jarvis — natural-language command interpreter + dispatcher.

Two halves:
  1. INTERPRETER  parse(text) -> Command   (NL -> machine command)
  2. DISPATCHER   execute(Command) -> Result (machine command -> real action)

The Command is the "machine language": a structured intent + args + safety class.
Actions operate on the real files in this folder (tasks.md, memory/, drafts/).

Usage:
  python jarvis.py "remind me to renew the domain friday"   # one-shot CLI
  python jarvis.py                                           # interactive REPL
  python jarvis.py serve                                     # web UI on :8765
"""

from __future__ import annotations
import sys, os, re, json, datetime, html
from dataclasses import dataclass, field, asdict

try:                       # Windows consoles default to cp1252; force UTF-8 for ⟦ ⟧
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = os.path.dirname(os.path.abspath(__file__))

def P(*parts): return os.path.join(ROOT, *parts)

# ---------------------------------------------------------------------------
# Safety classes
# ---------------------------------------------------------------------------
READONLY  = "read-only"
LOCAL     = "local-write"
DRAFT     = "draft-only"
CONFIRM   = "confirm"
FORBIDDEN = "forbidden-without-confirm"

# ---------------------------------------------------------------------------
# Command (the compiled "machine lang")
# ---------------------------------------------------------------------------
@dataclass
class Command:
    intent: str
    args: dict = field(default_factory=dict)
    safety: str = READONLY
    confidence: str = "high"

    def compiled(self) -> str:
        a = ", ".join(f"{k}:{json.dumps(v, ensure_ascii=False)}" for k, v in self.args.items())
        return f"⟦ intent={self.intent} | args={{{a}}} | safety={self.safety} | confidence={self.confidence} ⟧"

@dataclass
class Result:
    reply: str
    changed: list = field(default_factory=list)   # files touched
    needs_confirm: bool = False

# ---------------------------------------------------------------------------
# INTERPRETER  —  natural language  ->  Command
# ---------------------------------------------------------------------------
WEEKDAYS = ["monday","tuesday","wednesday","thursday","friday","saturday","sunday"]
DUE_WORDS = WEEKDAYS + ["today","tomorrow","tonight","next week","this week","eod","asap"]

def _find_due(t: str):
    for w in DUE_WORDS:
        if re.search(rf"\b{re.escape(w)}\b", t):
            return w
    m = re.search(r"\bby ([a-z0-9 ]+?)(?:[.,]|$)", t)
    return m.group(1).strip() if m else None

def _tone(t: str):
    if re.search(r"\b(polite|soft|gentle|kind|warm|diplomatic|nice)\b", t): return "softened"
    if re.search(r"\b(blunt|direct|firm|hard|terse|curt|short)\b", t): return "direct"
    return None

def parse(text: str) -> Command:
    raw = text.strip()
    t = " " + raw.lower().strip() + " "

    # --- delete (most guarded) ---
    if re.search(r"\bdelete\b", t):
        return Command("delete", {"target": raw}, FORBIDDEN, "high")

    # --- send ---
    if re.search(r"\b(send|fire off|fire it off|ship it)\b", t) and re.search(r"\b(it|that|this|email|draft|reply|message)\b", t):
        return Command("send", {"draft_ref": raw}, CONFIRM, "high")

    # --- brief ---
    if re.search(r"\b(brief me|briefing|good morning|morning|what'?s my day|what is my day)\b", t):
        return Command("brief", {"date": "today"}, READONLY, "high")

    # --- triage ---
    if re.search(r"\b(triage|what'?s in my inbox|go through my (mail|inbox|email)|check my (mail|inbox|email))\b", t):
        return Command("triage", {"scope": "unread"}, DRAFT, "high")

    # --- calendar ---
    if re.search(r"\b(find time|when can i|free slot|should i move|schedule a|book a|set up a meeting|put .* on (my|the) calendar)\b", t):
        return Command("calendar.suggest", {"what": raw}, CONFIRM, "high")

    # --- task.done ---
    if re.search(r"\b(done|finished|completed|knocked out|wrapped up)\b", t) and not re.search(r"\bnot\b", t):
        m = re.search(r"\b(?:done|finished|completed)\s+(?:with\s+)?(.*)$", raw, re.I)
        match = m.group(1).strip() if m and m.group(1).strip() else raw
        match = re.sub(r"^(i'?m\s+|i\s+|the\s+)", "", match, flags=re.I).strip(" .")
        return Command("task.done", {"match": match}, LOCAL, "med")

    # --- task.list ---
    if re.search(r"\b(my tasks|task list|what'?s on my list|what'?s open|show (me )?(my )?tasks|to-?do list|what do i (have|need) to do)\b", t):
        return Command("task.list", {}, READONLY, "high")

    # --- task.archive ---
    if re.search(r"\b(archive (done|completed|tasks)|clean up (my )?tasks)\b", t):
        return Command("task.archive", {}, LOCAL, "high")

    # --- draft ---
    if re.search(r"\b(draft|write|compose)\b.*\b(email|reply|message|note|response|doc|to)\b", t) \
       or re.search(r"\b(reply to|respond to|get back to)\b", t):
        to = None
        m = re.search(r"\b(?:to|for)\s+([A-Z][a-z]+)\b", raw)
        if m: to = m.group(1)
        about = re.sub(r"^.*?\b(?:draft|write|compose|reply to|respond to|get back to)\b\s*", "", raw, flags=re.I).strip()
        args = {"about": about or raw}
        if to: args["to"] = to
        tn = _tone(t)
        if tn: args["tone"] = tn
        return Command("draft", args, DRAFT, "high")

    # --- task.add ---
    if re.search(r"\b(remind me to|i need to|i have to|don'?t let me forget|add (a )?task|new task|todo|to-do|note to self|put .* on my list)\b", t):
        due = _find_due(t)
        text2 = re.sub(r"^.*?\b(remind me to|i need to|i have to|don'?t let me forget to|don'?t let me forget|add a task to|add a task|new task|todo:?|to-do:?|note to self:?)\b\s*",
                       "", raw, flags=re.I).strip()
        if due:
            text2 = re.sub(rf"\b(by\s+)?{re.escape(due)}\b", "", text2, flags=re.I).strip(" .,")
        args = {"text": text2 or raw}
        if due: args["due"] = due
        return Command("task.add", args, LOCAL, "high")

    # --- recall ---
    if re.search(r"\b(what do you know about|who is|remind me who|recall|what'?s .*'s)\b", t):
        return Command("recall", {"query": raw}, READONLY, "high")

    # --- memory.update ---
    if re.search(r"\b(actually|correction|that'?s wrong|update .* to|change .* to)\b", t):
        return Command("memory.update", {"raw": raw}, LOCAL, "med")

    # --- memory.save ---
    if re.search(r"\b(remember|note that|fyi|for the record|keep in mind|my .* is)\b", t):
        target = "people" if re.search(r"\b([A-Z][a-z]+)\b.*\b(is|works|leads|runs|manages|handles)\b", raw) else "facts"
        fact = re.sub(r"^.*?\b(remember that|remember|note that|fyi:?|for the record:?|keep in mind that|keep in mind)\b\s*",
                      "", raw, flags=re.I).strip()
        return Command("memory.save", {"target": target, "fact": fact or raw}, LOCAL, "med")

    # --- fallback ---
    return Command("unknown", {"raw": raw}, READONLY, "low")

# ---------------------------------------------------------------------------
# DISPATCHER  —  Command  ->  real action
# ---------------------------------------------------------------------------
def _read(path):
    try:
        with open(path, encoding="utf-8") as f: return f.read()
    except FileNotFoundError:
        return ""

def _write(path, s):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f: f.write(s)

def _slug(s):
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return (s or "draft")[:50]

def today():
    return datetime.date.today().isoformat()

def do_task_add(c: Command) -> Result:
    path = P("tasks.md")
    txt = _read(path) or "# Tasks\n\n_Newest at top._\n\n## Active\n\n_None yet._\n\n## Completed\n\n_None yet._\n"
    due = f" — _due {c.args['due']}_" if c.args.get("due") else ""
    line = f"- [ ] {c.args['text']}{due}  (added {today()})"
    if "_None yet._" in txt.split("## Completed")[0]:
        txt = txt.replace("_None yet._", line, 1)
    else:
        txt = re.sub(r"(## Active\n\n)", rf"\1{line}\n", txt, count=1)
    txt = re.sub(r"\n{3,}", "\n\n", txt).rstrip() + "\n"
    _write(path, txt)
    return Result(f"Added to tasks: {c.args['text']}{(' (due '+c.args['due']+')') if c.args.get('due') else ''}", [P("tasks.md")])

def do_task_done(c: Command) -> Result:
    path = P("tasks.md")
    lines = _read(path).splitlines()
    needle = c.args.get("match","").lower()
    hit = next((i for i, ln in enumerate(lines)
                if ln.strip().startswith("- [ ]") and needle and needle in ln.lower()), None)
    if hit is None:
        return Result(f"No open task matching \"{c.args.get('match')}\". Use task.list to see what's open.")
    done_line = lines[hit].replace("- [ ]", "- [x]", 1) + f"  (done {today()})"
    del lines[hit]
    out, inserted, past_completed = [], False, False
    for ln in lines:
        if ln.strip() == "_None yet._" and past_completed:
            continue  # drop the Completed-section placeholder
        out.append(ln)
        if ln.strip() == "## Completed" and not inserted:
            out.append(""); out.append(done_line)
            inserted = True; past_completed = True
    # collapse any run of blank lines to a single blank
    txt2 = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).rstrip() + "\n"
    _write(path, txt2)
    return Result(f"Marked done: {c.args.get('match')}", [path])

def do_task_list(c: Command) -> Result:
    txt = _read(P("tasks.md"))
    active = re.findall(r"^- \[ \] .*$", txt, re.M)
    if not active:
        return Result("No open tasks.")
    return Result("Open tasks:\n" + "\n".join(active))

def do_task_archive(c: Command) -> Result:
    txt = _read(P("tasks.md"))
    done = re.findall(r"^- \[x\] .*$", txt, re.M)
    if not done:
        return Result("Nothing completed to archive.")
    arch = P("briefings", f"tasks-archive-{today()}.md")
    _write(arch, f"# Archived tasks — {today()}\n\n" + "\n".join(done) + "\n")
    txt2 = re.sub(r"^- \[x\] .*$\n?", "", txt, flags=re.M)
    if "## Completed" in txt2 and "_None yet._" not in txt2.split("## Completed")[1]:
        txt2 = txt2.rstrip() + "\n\n_None yet._\n"
    _write(P("tasks.md"), txt2)
    return Result(f"Archived {len(done)} completed task(s) -> {os.path.relpath(arch, ROOT)}", [arch, P("tasks.md")])

def do_draft(c: Command) -> Result:
    about = c.args.get("about","(unspecified)")
    to = c.args.get("to","")
    tone = c.args.get("tone")
    subj = about[:60]
    slug = _slug((to + "-" if to else "") + about)
    path = P("drafts", f"{slug}.md")
    direct = f"Hi{(' '+to) if to else ''},\n\n[Direct variant] Re: {about}. " \
             "Getting to the point — here's where I land. <fill body>\n\nThanks,\nRin"
    soft = f"Hi{(' '+to) if to else ''},\n\n[Softened variant] Hope you're well. I wanted to follow up about {about}. " \
           "<fill body, warmer framing>\n\nBest,\nRin"
    body = (f"# Draft — {subj}\n\n**To:** {to or '(unspecified)'}  \n**About:** {about}  \n"
            f"**Tone requested:** {tone or 'both shown'}  \n**Status:** NOT SENT — review before sending.\n\n"
            f"---\n\n## Variant A — Direct\n\n{direct}\n\n---\n\n## Variant B — Softened\n\n{soft}\n")
    _write(path, body)
    return Result(f"Drafted two variants (direct + softened). Nothing sent. -> {os.path.relpath(path, ROOT)}", [path])

def do_memory_save(c: Command) -> Result:
    target = c.args.get("target","facts")
    path = P("memory", "people.md" if target == "people" else "facts.md")
    txt = _read(path)
    entry = f"- {c.args.get('fact')}"
    if "_None recorded yet._" in txt:
        txt = txt.replace("_None recorded yet._", entry)
    else:
        txt = txt.rstrip() + "\n" + entry + "\n"
    _write(path, txt)
    return Result(f"Saved to memory/{os.path.basename(path)}: {c.args.get('fact')}", [path])

def do_memory_update(c: Command) -> Result:
    return Result("Noted a correction — tell me exactly which line to change (old -> new) and I'll edit the memory file.")

def do_recall(c: Command) -> Result:
    facts = _read(P("memory","facts.md"))
    people = _read(P("memory","people.md"))
    q = c.args.get("query","")
    terms = [w for w in re.findall(r"[a-zA-Z]{3,}", q.lower())
             if w not in ("what","who","know","about","remind","recall","does","your")]
    hits = [ln for ln in (facts+"\n"+people).splitlines()
            if ln.strip().startswith("-") and any(term in ln.lower() for term in terms)]
    if hits:
        return Result("From memory:\n" + "\n".join(hits))
    return Result("Nothing in memory matches that yet.")

def do_brief(c: Command) -> Result:
    active = re.findall(r"^- \[ \] .*$", _read(P("tasks.md")), re.M)
    people = _read(P("memory","people.md"))
    followups = [ln.strip() for ln in people.splitlines()
                 if ln.strip().startswith("-") and ("follow" in ln.lower() or "owe" in ln.lower())]
    lines = [f"# Briefing — {today()}", ""]
    lines.append("**Calendar:** Google Calendar not connected — no events to show.")
    lines.append("**Email:** Gmail not connected — no inbox summary.")
    lines.append("")
    lines.append("**Open tasks:**")
    lines += (["  " + a for a in active] if active else ["  (none)"])
    lines.append("")
    lines.append("**Follow-ups owed:** " + (", ".join(followups) if followups else "none on file"))
    out = "\n".join(lines)
    _write(P("briefings", f"{today()}.md"), out + "\n")
    return Result(out + f"\n\n_(saved to briefings/{today()}.md — mail & calendar sections empty until connectors are live)_",
                  [P("briefings", f"{today()}.md")])

def do_triage(c: Command) -> Result:
    return Result("Can't triage — Gmail isn't connected, so I have no inbox to read. "
                  "Connect it and I'll group unread into Needs reply / Needs decision / FYI / Junk and draft the replies.")

def do_calendar(c: Command) -> Result:
    return Result("I can suggest, never book. But Calendar isn't connected, so I can't see your availability. "
                  "Tell me the constraints and I'll propose times — you place them.", needs_confirm=True)

def do_send(c: Command) -> Result:
    return Result("Hold — I never send without your explicit go-ahead in-session, and there's no mail connector live anyway. "
                  "Point me at the draft and confirm, and I'll prep it for you to send.", needs_confirm=True)

def do_delete(c: Command) -> Result:
    return Result("Blocked. Deletion needs your explicit confirmation including the word \"delete\" and the exact target. "
                  "I won't remove anything otherwise.", needs_confirm=True)

def do_unknown(c: Command) -> Result:
    return Result(f"I didn't map that to a command. Best guess aside, tell me the goal in a few words "
                  f"(task / draft / brief / triage / recall / remember). You said: \"{c.args.get('raw')}\"")

DISPATCH = {
    "task.add": do_task_add, "task.done": do_task_done, "task.list": do_task_list,
    "task.archive": do_task_archive, "draft": do_draft, "memory.save": do_memory_save,
    "memory.update": do_memory_update, "recall": do_recall, "brief": do_brief,
    "triage": do_triage, "calendar.suggest": do_calendar, "send": do_send,
    "delete": do_delete, "unknown": do_unknown,
}

def execute(c: Command) -> Result:
    return DISPATCH.get(c.intent, do_unknown)(c)

def handle(text: str):
    c = parse(text)
    r = execute(c)
    return c, r

# ---------------------------------------------------------------------------
# Web server (stdlib only)
# ---------------------------------------------------------------------------
def serve(port=8765):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    page = _read(P("ja.html")).encode("utf-8")

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, code, body, ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            if self.path in ("/", "/index.html", "/ja.html"):
                self._send(200, _read(P("ja.html")).encode("utf-8"), "text/html; charset=utf-8")
            else:
                self._send(404, b"not found", "text/plain")
        def do_POST(self):
            if self.path != "/api/command":
                return self._send(404, b'{"error":"not found"}')
            n = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(n) or b"{}")
            c, r = handle(data.get("text", ""))
            self._send(200, json.dumps({
                "compiled": c.compiled(), "intent": c.intent, "args": c.args,
                "safety": c.safety, "confidence": c.confidence,
                "reply": r.reply, "changed": [os.path.relpath(p, ROOT) for p in r.changed],
                "needs_confirm": r.needs_confirm,
            }).encode("utf-8"))

    print(f"Jarvis serving on http://localhost:{port}  (Ctrl+C to stop)")
    HTTPServer(("127.0.0.1", port), H).serve_forever()

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv):
    if argv and argv[0] == "serve":
        port = int(argv[1]) if len(argv) > 1 else 8765
        return serve(port)
    if argv:
        c, r = handle(" ".join(argv))
        print(c.compiled())
        print(r.reply)
        if r.changed:
            print("  changed: " + ", ".join(os.path.relpath(p, ROOT) for p in r.changed))
        return
    # REPL
    print("Jarvis REPL — type a command, 'quit' to exit.")
    while True:
        try:
            line = input("\n› ").strip()
        except (EOFError, KeyboardInterrupt):
            print(); break
        if line.lower() in ("quit", "exit"): break
        if not line: continue
        c, r = handle(line)
        print("  " + c.compiled())
        print("  " + r.reply.replace("\n", "\n  "))

if __name__ == "__main__":
    main(sys.argv[1:])
