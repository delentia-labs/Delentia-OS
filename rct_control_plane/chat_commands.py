"""
Round 58: slash commands in chat (/help, /whoami, /status, /jobs, /approvals, /search, /model).

A message whose FIRST word is a known command (`/status`, `/search invoice`) is answered by this module and never reaches the model: no episode, no tool, no tokens spent.
That is what makes them safe to expose on every channel:

  * they only READ, and only the asking person's own data (their namespace's jobs, approvals and episodes); nothing here changes a file, a job, an approval or a setting - with ONE narrow
    exception from Round 61: `/remember <id>` and `/skip <id>` answer a suggestion the runtime made from the person's own words (memory_nudge.py) and act on that one suggestion, in the
    asking person's own namespace, nothing else;
  * they cannot approve anything: an approval is a signature from the owner's own device, so `/approvals` only lists ids that wait;
  * only an allowed sender gets here (the allowlist and pairing are checked before), and a text that merely starts with a slash but is not a one-word command
    (`/etc/hosts please read this`) is an ordinary goal and goes to the model as always;
  * what they print comes from the runtime's own tables, never from model output or from a stored third-party text (goals the person wrote are shown back to them, clipped).
"""
from __future__ import annotations

import re
import time
from typing import Any, Callable, Dict, List, Optional

_COMMAND = re.compile(r"^/([a-z]{2,12})(?:@\w+)?(?:\s+(.*))?$", re.DOTALL)
MAX_REPLY = 1800
_CLIP = 120


def _clip(text: Any, n: int = _CLIP) -> str:
    one = " ".join(str(text or "").split())
    return one if len(one) <= n else one[: n - 1] + "…"


def parse(text: str) -> Optional[tuple]:
    """(name, argument) when the message is a slash command; None when it is an ordinary goal."""
    m = _COMMAND.match((text or "").strip())
    if not m:
        return None
    name = m.group(1)
    return (name, (m.group(2) or "").strip()) if name in COMMANDS or name in ("start",) else None


def _help(ctx: Dict[str, Any], arg: str) -> str:
    lines = ["Commands (they only read your own data and never start the agent):"]
    lines += [f"/{name} - {doc}" for name, (_, doc) in COMMANDS.items()]
    lines.append("Anything else you write is a request for the agent.")
    return "\n".join(lines)


def _whoami(ctx: Dict[str, Any], arg: str) -> str:
    return f"channel: {ctx['channel']}\nyour id: {ctx['sender_id']}\nyour space (memory, skills, approvals): {ctx['namespace']}"


def _status(ctx: Dict[str, Any], arg: str) -> str:
    from rct_control_plane import audit_witness
    from rct_control_plane.session_search import SessionLog
    p = ctx["persistence"]
    out: List[str] = []
    try:
        out.append(f"episodes you have run: {SessionLog(p).count(ctx['namespace'])}")
    except Exception:
        out.append("episodes you have run: unknown")
    try:
        with p._connect() as conn:
            report = audit_witness.status(conn)
        out.append("log protection: " + str(report.get("plain") or "unknown"))
    except Exception:
        out.append("log protection: unknown")
    return "\n".join(out)


def _jobs(ctx: Dict[str, Any], arg: str) -> str:
    from rct_control_plane.cron_jobs import CronService
    jobs = CronService(ctx["persistence"]).list(namespace=ctx["namespace"])
    if not jobs:
        return "You have no scheduled jobs. Ask the agent, for example: remind me every weekday at 9 to check the build."
    lines = [f"{j['id']}: {_clip(j['name'], 50)} - {j['schedule_meaning']}" + ("" if j["enabled"] else " (off)") for j in jobs[:10]]
    return "Your scheduled jobs:\n" + "\n".join(lines)


def _approvals(ctx: Dict[str, Any], arg: str) -> str:
    from rct_control_plane.approvals import PendingActionStore
    waiting = [a for a in PendingActionStore(ctx["persistence"]).list(status="PENDING", limit=200) if a.namespace == ctx["namespace"]]
    if not waiting:
        return "Nothing of yours is waiting for a human signature."
    lines = [f"{a.approval_id}: {a.tool_name} - {_clip(a.goal, 70)}" for a in waiting[:10]]
    return ("Waiting for the owner's signature (you cannot sign these from chat; the owner does it on their own device):\n" + "\n".join(lines))


def _search(ctx: Dict[str, Any], arg: str) -> str:
    from rct_control_plane.session_search import SessionLog
    hits = SessionLog(ctx["persistence"]).search(ctx["namespace"], arg, limit=5)
    if not hits:
        return "Nothing in your earlier requests matches." if arg else "You have no earlier requests yet."
    when = lambda t: time.strftime("%Y-%m-%d", time.gmtime(t))       # noqa: E731
    return "\n".join(f"{when(h['at'])}  {_clip(h['goal'], 80)}\n  -> {_clip(h['answer'], 140) or '(no answer)'}" for h in hits)


def _model(ctx: Dict[str, Any], arg: str) -> str:
    from rct_control_plane.model_config import resolve_model_selection
    sel = resolve_model_selection()
    return f"model: {sel.model} via {sel.provider} (set on the host; it cannot be changed from chat)"


def _suggestions(ctx: Dict[str, Any], arg: str) -> str:
    from rct_control_plane.memory_nudge import MemoryCandidates, nudge_text
    pending = MemoryCandidates(ctx["persistence"]).list(ctx["namespace"], "pending", limit=10)
    return nudge_text(pending).lstrip("\n") if pending else "Nothing is waiting for your yes or no."


def _remember(ctx: Dict[str, Any], arg: str) -> str:
    from rct_control_plane.memory_nudge import MemoryCandidates
    if not arg:
        return "Say which one: /remember <id> (the id is under the suggestion; /suggestions lists them)."
    try:
        done = MemoryCandidates(ctx["persistence"]).accept(arg.split()[0], ctx["namespace"])
    except ValueError as exc:
        return str(exc).capitalize() + "."
    return f"Remembered: {done['text']}"


def _skip(ctx: Dict[str, Any], arg: str) -> str:
    from rct_control_plane.memory_nudge import MemoryCandidates
    if not arg:
        return "Say which one: /skip <id>."
    try:
        MemoryCandidates(ctx["persistence"]).dismiss(arg.split()[0], ctx["namespace"])
    except ValueError as exc:
        return str(exc).capitalize() + "."
    return "Okay, I will not keep that."


def _questions(ctx: Dict[str, Any], arg: str) -> str:
    from rct_control_plane.clarifications import ClarificationStore
    waiting = ClarificationStore(ctx["persistence"]).list(namespace=ctx["namespace"], status="PENDING", limit=10)
    if not waiting:
        return "Nothing is waiting for your answer."
    lines = [f"{c.clarification_id}: {_clip(c.question, 160)}" for c in waiting]
    return "Waiting for your answer (reply with /answer <id> <your answer>):\n" + "\n".join(lines)


def _answer(ctx: Dict[str, Any], arg: str) -> str:
    from rct_control_plane.clarifications import ClarificationError, ClarificationStore
    parts = arg.split(None, 1)
    if len(parts) < 2:
        return "Say which question and what you answer: /answer <id> <your answer>."
    try:
        done = ClarificationStore(ctx["persistence"]).answer(parts[0], ctx["namespace"], parts[1])
    except ClarificationError as exc:
        return str(exc).capitalize() + "."
    return (f"Noted as version {done.new_intent_version} of your request. To run it again with your answer, send the same request again (it is attached once); "
            f"to keep the result as it is, send /accept {done.clarification_id}.")


def _accept(ctx: Dict[str, Any], arg: str) -> str:
    from rct_control_plane.clarifications import ClarificationError, ClarificationStore
    if not arg.strip():
        return "Say which one: /accept <id>."
    try:
        ClarificationStore(ctx["persistence"]).accept(arg.split()[0], ctx["namespace"])
    except ClarificationError as exc:
        return str(exc).capitalize() + "."
    return "Okay, I will keep the result as it is. Nothing was run again."


def _mode(ctx: Dict[str, Any], arg: str) -> str:
    """Autonomy modes v0.1 (B2): show, tighten, or lift a strict you set yourself. A strict the owner set stays until the owner lifts it."""
    from rct_control_plane import autonomy
    want = arg.strip().lower()
    if not want:
        e = autonomy.entry(ctx["namespace"])
        who = {"owner": "the owner", "self": "you"}.get(str(e.get("set_by")), "the default")
        return f"guard: {e['mode']} (set by {who}). /mode strict asks before every write or command; /mode flow goes back to the normal rules."
    if want not in autonomy.MODES:
        return "use /mode, /mode strict or /mode flow"
    try:
        row = autonomy.set_mode(ctx["namespace"], want, set_by="self", source="chat", persistence=ctx.get("persistence"))
    except autonomy.AutonomyError as exc:
        return f"not changed: {exc}"
    if want == "strict":
        return f"guard: strict from your next action (was {row['from']})."
    return f"guard: flow from your next request (was {row['from']}); a request already running stays strict until it ends."


COMMANDS: Dict[str, tuple] = {
    "help": (_help, "this list"),
    "whoami": (_whoami, "who the agent thinks you are"),
    "status": (_status, "your episode count and how well the audit log is protected"),
    "jobs": (_jobs, "your scheduled jobs"),
    "approvals": (_approvals, "your requests that wait for the owner's signature"),
    "search": (_search, "search your earlier requests: /search <words>"),
    "model": (_model, "which model answers"),
    "mode": (_mode, "guard: /mode, /mode strict (ask before every write or command), /mode flow (normal rules)"),
    "suggestions": (_suggestions, "things I offered to remember for you"),
    "remember": (_remember, "keep a suggestion: /remember <id>"),
    "skip": (_skip, "throw a suggestion away: /skip <id>"),
    "questions": (_questions, "questions I am waiting on you for"),
    "answer": (_answer, "answer one: /answer <id> <your answer>"),
    "accept": (_accept, "keep a result as it is: /accept <id>"),
}
_ALIASES: Dict[str, Callable[..., str]] = {"start": _help}


def handle(kernel: Any, channel: str, sender_id: Any, namespace: str, text: str) -> Optional[str]:
    """The reply to a slash command, or None when `text` is an ordinary goal. Never raises."""
    parsed = parse(text)
    if parsed is None:
        return None
    name, arg = parsed
    fn = COMMANDS[name][0] if name in COMMANDS else _ALIASES[name]
    ctx = {"channel": channel, "sender_id": str(sender_id), "namespace": namespace, "persistence": getattr(kernel, "_persistence", None)}
    try:
        return fn(ctx, arg)[:MAX_REPLY]
    except Exception as exc:                  # a broken table must not become a crash in the gateway
        return f"/{name} could not be answered ({type(exc).__name__})."
