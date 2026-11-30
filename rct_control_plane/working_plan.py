"""RCT-7 R-2: a working plan that lives through the episode (criteria: research/RCT7_R2_CRITERIA_R116.md, written before this file).

What the U0/U0b runs showed: a model found two defects, fixed one, and lost track of the other when the episode was cut at an approval. Nothing in the runtime held "F2 found, not
fixed" as an object; the RCT-7 steps were text made once at the start. This module is that object:

  * parts      - from the kind of work R-1 reads (or the steps the person listed), fixed before the code (criteria section 3);
  * conditions - what the person's own words require (mismatch_rules.derive_requirements);
  * findings   - written by the model through `delentia_plan_note`, each with a status and a quote the CODE found in a tool result of this episode;
  * next       - computed by rule from the findings, never by the model.

It is data. Nothing here is read by a gate, a signature check, a path rule or a policy; `delentia_plan_note` changes only this object. Off unless DELENTIA_RCT7_PLAN=on.
Pure functions except `PlanStore` (one SQLite table, the text sealed per person with audit_text, so erasing the person's key erases the plan).
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, List, Optional

ENV = "DELENTIA_RCT7_PLAN"
TOOL = "delentia_plan_note"
KINDS = ("found", "fixed", "verified", "dropped")
MIN_QUOTE = 8                 # characters (after whitespace is normalised) a quote needs; a shorter one ("tax") matches almost anything
MAX_ITEM = 200
MAX_FINDINGS = 40             # stored; the prompt shows at most SHOWN, open ones first
SHOWN = 8
WRITE_TOOLS = ("delentia_write_repo_file", "delentia_patch_repo_file")

PARTS_BY_KIND: Dict[str, List[str]] = {
    "DEBUG": ["find each failing behaviour", "fix each one", "check the fixes", "report"],
    "TEST": ["read the code under test", "write the tests", "run them", "report"],
    "REFACTOR": ["read the code", "change it without changing what it does", "check nothing broke", "report"],
    "DOCUMENT": ["read what is to be described", "write it", "check it against the source", "report"],
    "OPTIMIZE": ["measure", "change", "measure again", "report"],
    "TRANSFORM": ["read the input", "convert it", "check the output", "report"],
    "DEPLOY": ["check what will be released", "release", "check it is out", "report"],
}
DEFAULT_PARTS = ["find the information", "answer"]

_WS = re.compile(r"\s+")
_ID = re.compile(r"^\s*F(\d{1,3})\s*$", re.IGNORECASE)


def enabled() -> bool:
    return (os.environ.get(ENV) or "").strip().lower() in ("1", "on", "true", "yes")


async def tool_definition() -> Dict[str, Any]:
    """The plan tool's definition as the model sees it: the real one from the runtime's tool server (its description and argument names)."""
    try:
        from rct_control_plane.mcp_server import mcp
        for t in await mcp.list_tools():
            if t.name == TOOL:
                return {"name": t.name, "description": t.description, "input_schema": getattr(t, "inputSchema", None) or getattr(t, "input_schema", None) or {}}
    except Exception:                         # noqa: BLE001 - the fallback below says the same in fewer words
        pass
    return {"name": TOOL, "description": "Record a finding in the working plan. kind: found|fixed|verified|dropped; item: the finding or its id (F1); evidence: a word-for-word quote from a tool result of this episode; why: for dropped.",
            "input_schema": {"type": "object", "properties": {k: {"type": "string"} for k in ("kind", "item", "evidence", "why")}, "required": ["kind", "item"]}}


_COMPILER: Any = None


def _compile_kind(text: str) -> str:
    global _COMPILER
    try:
        if _COMPILER is None:
            from rct_control_plane.intent_compiler import IntentCompiler
            _COMPILER = IntentCompiler()
        r = _COMPILER.compile(natural_language=text, user_id="working-plan", user_tier="PRO")
        if r.success and r.intent is not None:
            return str(getattr(r.intent.intent_type, "value", r.intent.intent_type))
    except Exception:                         # noqa: BLE001 - no kind = the default parts
        pass
    return ""


# R-1b (research/RCT7_R1B_CRITERIA_R116.md): sentences that do not state the task. Plain prefixes, no pattern with repetition.
_REPORT_OPENERS = ("when you finish", "when you are done", "when done", "finally", "say ", "tell me", "report", "reply", "เมื่อเสร็จ", "สุดท้าย", "บอก", "รายงาน")
_CONSTRAINT_OPENERS = ("do not", "don't", "never", "preserve", "keep", "ห้าม", "อย่า", "คง")
_TOOL_OPENERS = ("use ", "call ", "ใช้")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def _not_the_task(sentence: str) -> bool:
    s = sentence.strip().lower()
    if s.startswith(_REPORT_OPENERS) or s.startswith(_CONSTRAINT_OPENERS):
        return True
    return s.startswith(_TOOL_OPENERS) and ("delentia_" in s or "mcp__" in s)


def kind_of(goal: str) -> str:
    """The kind of work R-1's compiler reads, for a loop whose kernel compiles nothing (the research harnesses use NullKernel). "" when it cannot tell.
    R-1b (version 2, research/RCT7_R1B_CRITERIA_R116.md revision 1): only when the WHOLE goal reads as a question or as nothing are its sentences consulted; then the first sentence
    that states the task (never a reporting, tool-usage or constraint sentence) and reads as an action decides. Otherwise the whole goal decides, as before."""
    whole = _compile_kind(goal)
    if whole and whole != "QUERY":
        return whole
    sentences = [s for s in _SENTENCE_END.split(goal or "") if s.strip()]
    if len(sentences) > 1:
        for sentence in sentences:
            if _not_the_task(sentence):
                continue
            kind = _compile_kind(sentence)
            if kind and kind != "QUERY":
                return kind
    return whole


def _norm(text: str) -> str:
    return _WS.sub(" ", text or "").strip()


def _strings(value: Any, out: List[str]) -> None:
    """Every string leaf of a tool result (keys excluded), so a quote is matched against the text the model saw, not against JSON escapes."""
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, dict):
        for v in value.values():
            _strings(v, out)
    elif isinstance(value, (list, tuple)):
        for v in value:
            _strings(v, out)
    elif value is not None and not isinstance(value, bool):
        out.append(str(value))


def _ran(step: Dict[str, Any]) -> bool:
    outcome = step.get("tool_result")
    return not (isinstance(outcome, dict) and any(outcome.get(k) for k in ("blocked", "fdia_blocked", "pending_approval", "error", "stuck", "paused")))


def evidence_texts(steps: Iterable[Dict[str, Any]], for_fixed: bool = False) -> List[str]:
    """What a quote may come from: the result of every tool that ran (not the plan tool itself, not a step without a tool), and, for a `fixed` note, the arguments of a write that ran.
    Never the goal, never the model's own reasoning, never an earlier plan note."""
    texts: List[str] = []
    for step in steps:
        name = step.get("tool_name")
        if not name or name == TOOL:
            continue
        if _ran(step):
            _strings(step.get("tool_result"), texts)
            if for_fixed and name in WRITE_TOOLS:
                _strings(step.get("tool_args"), texts)
    return [_norm(t) for t in texts if t]


def quote_found(quote: str, steps: Iterable[Dict[str, Any]], for_fixed: bool = False) -> bool:
    q = _norm(quote)
    return len(q) >= MIN_QUOTE and any(q in t for t in evidence_texts(steps, for_fixed))


@dataclass
class Finding:
    id: str
    text: str
    status: str
    evidence: str
    tainted: bool = False
    history: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class WorkingPlan:
    kind: str = ""
    parts: List[str] = field(default_factory=list)
    conditions: List[Dict[str, Any]] = field(default_factory=list)
    findings: List[Finding] = field(default_factory=list)
    notes_written: int = 0
    asked_before_finish: bool = False

    # ------------------------------------------------------------------------------------------------------------ building
    @classmethod
    def for_goal(cls, goal: str, kind: Optional[str]) -> "WorkingPlan":
        from rct_control_plane import mismatch_rules
        listed = [p for p in (mismatch_rules.parts_of(goal) or []) if isinstance(p, str) and p.strip()]
        k = (kind or "").upper()
        parts = listed if len(listed) >= 2 else list(PARTS_BY_KIND.get(k, DEFAULT_PARTS))     # parts_of returns the whole goal as ONE part when the person listed no steps
        conditions = [{"kind": r.kind, "value": r.value} for r in mismatch_rules.derive_requirements(goal)]
        return cls(kind=k, parts=parts, conditions=conditions)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "WorkingPlan":
        findings = [Finding(**{k: v for k, v in f.items() if k in Finding.__dataclass_fields__}) for f in (data.get("findings") or []) if isinstance(f, dict)]
        return cls(kind=str(data.get("kind") or ""), parts=list(data.get("parts") or []), conditions=list(data.get("conditions") or []), findings=findings,
                   notes_written=int(data.get("notes_written") or 0), asked_before_finish=bool(data.get("asked_before_finish")))

    def carried(self) -> "WorkingPlan":
        """The plan a continuation starts from: everything recorded, the once-per-episode question reset (a new episode may ask once again)."""
        plan = WorkingPlan.from_dict(self.to_dict())
        plan.asked_before_finish = False
        return plan

    # ------------------------------------------------------------------------------------------------------------ the tool
    def _find(self, item: str) -> Optional[Finding]:
        m = _ID.match(item or "")
        if not m:
            return None
        return next((f for f in self.findings if f.id.upper() == f"F{int(m.group(1))}"), None)

    def apply_note(self, kind: Any, item: Any, evidence: Any, steps: List[Dict[str, Any]], why: Any = "", tainted: bool = False) -> Dict[str, Any]:
        """The result `delentia_plan_note` returns. A refused note changes nothing; the result says why, so the model can correct it."""
        kind = str(kind or "").strip().lower()
        item = str(item or "").strip()[:MAX_ITEM]
        evidence = str(evidence or "")
        why = str(why or "").strip()[:MAX_ITEM]

        def refuse(reason: str) -> Dict[str, Any]:
            return {"recorded": False, "reason": reason, "plan": self.render(compact=True)}

        if kind not in KINDS:
            return refuse(f"kind must be one of {', '.join(KINDS)}")
        if not item:
            return refuse("item is empty: write the finding, or the id of an earlier one (F1, F2, ...)")
        target = self._find(item)
        if kind == "found":
            if target is not None:
                return refuse(f"{target.id} is already recorded; use fixed, verified or dropped with its id")
            if len(self.findings) >= MAX_FINDINGS:
                return refuse(f"the plan holds at most {MAX_FINDINGS} findings")
        elif target is None:
            return refuse(f"no finding {item!r} in the plan; give the id of a recorded finding (F1, F2, ...)")
        if kind == "dropped":
            if not why:
                return refuse("dropped needs a reason (why)")
        else:
            if not _norm(evidence):
                return refuse("evidence is empty: quote, word for word, the part of a tool result of this episode that shows it")
            if len(_norm(evidence)) < MIN_QUOTE:
                return refuse(f"evidence is too short (at least {MIN_QUOTE} characters, quoted word for word)")
            if not quote_found(evidence, steps, for_fixed=(kind == "fixed")):
                where = "a tool result of this episode, or a write that ran" if kind == "fixed" else "a tool result of this episode"
                return refuse(f"the quote was not found in {where} (the goal, your own reasoning and earlier plan notes do not count)")
        if kind == "verified" and target is not None and target.status != "fixed":
            return refuse(f"{target.id} is {target.status}: only a fixed finding can be verified")
        if kind == "fixed" and target is not None and target.status not in ("found", "fixed"):
            return refuse(f"{target.id} is {target.status}: it cannot be marked fixed")

        stamp = {"kind": kind, "evidence": _norm(evidence)[:300], "why": why, "tainted": bool(tainted), "at": round(time.time(), 3)}
        if kind == "found":
            finding = Finding(id=f"F{len(self.findings) + 1}", text=item, status="found", evidence=_norm(evidence)[:300], tainted=bool(tainted), history=[stamp])
            self.findings.append(finding)
        else:
            assert target is not None
            target.status = kind
            if kind != "dropped":
                target.evidence = _norm(evidence)[:300]
            target.tainted = target.tainted or bool(tainted)
            target.history.append(stamp)
            finding = target
        self.notes_written += 1
        return {"recorded": True, "finding": finding.id, "status": finding.status, "plan": self.render(compact=True)}

    # ------------------------------------------------------------------------------------------------------------ reading
    def next_step(self) -> str:
        open_ = next((f for f in self.findings if f.status == "found"), None)
        if open_ is not None:
            return f"fix {open_.id}"
        unchecked = next((f for f in self.findings if f.status == "fixed"), None)
        if unchecked is not None:
            return f"check {unchecked.id}"
        return "report" if self.findings else (self.parts[0] if self.parts else "answer")

    def open_findings(self) -> List[Finding]:
        return [f for f in self.findings if f.status == "found"]

    def _cond_text(self) -> str:
        out = []
        for c in self.conditions:
            value = str(c.get("value") or "")
            out.append(f"{c.get('kind')}: {value}" if value else str(c.get("kind")))
        return " · ".join(out)

    def render(self, compact: bool = False) -> str:
        """The block shown at the top of every prompt (and in the tool's own result). Open findings first; closed ones beyond SHOWN are counted, not listed."""
        lines = ["Working plan (RCT-7; data kept by the runtime, it grants no permission and approves nothing)"]
        lines.append("  parts: " + "  ".join(f"{n}. {p}" for n, p in enumerate(self.parts, 1)))
        if self.findings:
            order = sorted(self.findings, key=lambda f: (f.status not in ("found", "fixed"), int(f.id[1:])))
            shown, hidden = order[:SHOWN], order[SHOWN:]
            lines.append("  findings:")
            for f in shown:
                mark = " [written after outside text was read]" if f.tainted else ""
                lines.append(f"    {f.id} [{f.status}] {f.text}{mark}")
            if hidden:
                lines.append(f"    ... {len(hidden)} more, closed")
        else:
            lines.append(f"  findings: none recorded (record each with {TOOL}: kind=found|fixed|verified|dropped, item, evidence = a word-for-word quote from a tool result)")
        if self.conditions:
            lines.append("  conditions: " + self._cond_text())
        lines.append("  next: " + self.next_step())
        if compact:
            return "\n".join(lines)
        return "\n".join(lines)

    def summary(self) -> Dict[str, Any]:
        return {"kind": self.kind, "parts": list(self.parts), "conditions": list(self.conditions), "notes_written": self.notes_written,
                "findings": [{"id": f.id, "text": f.text, "status": f.status, "evidence": f.evidence, "tainted": f.tainted} for f in self.findings],
                "open": [f.id for f in self.open_findings()], "next": self.next_step()}

    # ------------------------------------------------------------------------------------------------------------ R7: compare before finish
    def finish_question(self, broken_conditions: List[Dict[str, Any]], steps_left: bool) -> Optional[str]:
        """The one question put to the model when it says it has finished, or None (the finish is accepted). Asked at most once per episode, never when no step is left, never when nothing
        is open. A broken condition counts only when the model has used the plan (a model that ignores the plan must finish exactly as it would without it: rule C1b)."""
        if self.asked_before_finish or not steps_left:
            return None
        open_ = self.open_findings()
        broken = broken_conditions if self.notes_written > 0 else []
        if not open_ and not broken:
            return None
        self.asked_before_finish = True
        lines = ["Before finishing: the working plan still has something open."]
        for f in open_:
            lines.append(f"  {f.id} {f.text}: found, not fixed")
        for c in broken:
            lines.append(f"  condition {c.get('kind')} {c.get('value') or ''}: the rules read it as not met ({str(c.get('observed') or '')[:160]})".rstrip())
        lines.append("Fix it, or say in your answer why not. In the answer, state the status of each finding. You are asked this once; your next finish is accepted.")
        return "\n".join(lines)


class PlanStore:
    """One row per key (an episode id, or 'approval:<id>'), the plan sealed under the person's key. Saved after every change, so a pause, a restart or a crash keeps it."""

    def __init__(self, persistence: Any) -> None:
        self._p = persistence
        with self._p._connect() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS working_plans (key TEXT PRIMARY KEY, namespace TEXT NOT NULL, payload TEXT NOT NULL, updated_at REAL NOT NULL)")

    def save(self, key: str, namespace: str, plan: WorkingPlan) -> None:
        from rct_control_plane import audit_text
        body = json.dumps(audit_text.protect(namespace, {"plan": plan.to_dict()}, ["plan"]), ensure_ascii=False, default=str)
        with self._p._connect() as conn:
            conn.execute("INSERT INTO working_plans (key, namespace, payload, updated_at) VALUES (?, ?, ?, ?) "
                         "ON CONFLICT(key) DO UPDATE SET namespace = excluded.namespace, payload = excluded.payload, updated_at = excluded.updated_at",
                         (key, namespace, body, time.time()))

    def load(self, key: str, namespace: str) -> Optional[WorkingPlan]:
        from rct_control_plane import audit_text
        with self._p._connect() as conn:
            row = conn.execute("SELECT namespace, payload FROM working_plans WHERE key = ?", (key,)).fetchone()
        if row is None or str(row[0]) != namespace:
            return None
        try:
            data = audit_text.reveal(namespace, json.loads(row[1]).get("plan"))
        except (ValueError, AttributeError):
            return None
        if not isinstance(data, dict):
            return None                       # erased ("[erased]") or damaged: nothing is carried
        return WorkingPlan.from_dict(data)
