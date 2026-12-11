"""Workflow templates for the Desk's Cron page (Round 120O, D7b; criteria research/DESK_STATUS_D7_CRITERIA_R120.md).

A template is a starting point, never a job: the page fills in the existing form and the person saves it. For each step the gate it would meet is COMPUTED from the
policy in force right now (the owner's file, else the default starter), the built-in floor and the autonomy mode, so the preview cannot drift from what will happen.
The data gate (D/I) can still ask at the first run of a new goal; that depends on the evidence at run time and is said on the page, not guessed here.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

OWNER_NAMESPACE = "owner"

# (id, title, goal, schedule, steps). Schedules are written in words the nl_schedule parser reads (a test parses every one). Tools are real registry names
# (a test checks), with example arguments so argument-aware rules can be judged.
TEMPLATES: List[Dict[str, Any]] = [
    {
        "id": "morning-brief",
        "workflow": "W03",
        "title": {"en": "Morning brief from your notes", "th": "สรุปเช้าจากโน้ตของคุณ"},
        "goal": {"en": "Read the files in notes/ that changed since yesterday and write a short brief to briefs/today.md, citing the file each point came from.",
                 "th": "อ่านไฟล์ใน notes/ ที่เปลี่ยนตั้งแต่เมื่อวาน แล้วเขียนสรุปสั้น ๆ ลง briefs/today.md โดยบอกว่าแต่ละข้อมาจากไฟล์ไหน"},
        "schedule": {"en": "every weekday at 08:00", "th": "ทุกวันธรรมดาตอน 08:00"},
        "steps": [("delentia_search_repo_files", {"query": "notes/"}), ("delentia_read_repo_file", {"relative_path": "notes/today.md"}),
                  ("delentia_write_repo_file", {"relative_path": "briefs/today.md", "content": "..."})],
    },
    {
        "id": "web-watch",
        "workflow": "W03",
        "title": {"en": "Watch a topic on the web", "th": "ติดตามหัวข้อบนเว็บ"},
        "goal": {"en": "Search the web for news about <your topic>, read the two most relevant pages and save a cited summary to the exchange folder as topic-weekly.md.",
                 "th": "ค้นเว็บหาข่าวเรื่อง <หัวข้อของคุณ> อ่าน 2 หน้าที่ตรงที่สุด แล้วบันทึกสรุปพร้อมแหล่งอ้างอิงในโฟลเดอร์ exchange ชื่อ topic-weekly.md"},
        "schedule": {"en": "every monday at 09:00", "th": "ทุกวันจันทร์ 09:00"},
        "steps": [("delentia_web_search", {"query": "<your topic>"}), ("delentia_crawl_url", {"url": "https://example.org/article"}),
                  ("delentia_save_exchange_file", {"filename": "topic-weekly.md", "content": "..."})],
    },
    {
        "id": "test-health",
        "workflow": "W01",
        "title": {"en": "Evening test check", "th": "ตรวจเทสต์ตอนเย็น"},
        "goal": {"en": "Run the test suite with pytest -q and write the result, with the names of any failing tests, to reports/tests.md.",
                 "th": "รันเทสต์ด้วย pytest -q แล้วเขียนผลพร้อมชื่อเทสต์ที่ไม่ผ่านลง reports/tests.md"},
        "schedule": {"en": "every day at 18:00", "th": "ทุกวันตอน 18:00"},
        "steps": [("delentia_run_sandboxed_command", {"command": "pytest -q"}),
                  ("delentia_write_repo_file", {"relative_path": "reports/tests.md", "content": "..."})],
    },
    {
        "id": "weekly-review",
        "workflow": "W11",
        "title": {"en": "Weekly review of what the agent did", "th": "ทบทวนประจำสัปดาห์ว่าเอเจนต์ทำอะไรไปบ้าง"},
        "goal": {"en": "Read this week's audit log and past sessions, and write a review to reports/week.md: what ran, what was refused, what waited for a signature.",
                 "th": "อ่านบันทึกตรวจสอบและเซสชันของสัปดาห์นี้ แล้วเขียนทบทวนลง reports/week.md: อะไรทำแล้ว อะไรถูกปฏิเสธ อะไรรอการลงชื่อ"},
        "schedule": {"en": "every friday at 17:00", "th": "ทุกวันศุกร์ 17:00"},
        "steps": [("delentia_query_audit_log", {}), ("delentia_search_sessions", {"query": "this week"}),
                  ("delentia_write_repo_file", {"relative_path": "reports/week.md", "content": "..."})],
    },
    {
        "id": "memory-recall",
        "workflow": "W08",
        "title": {"en": "Daily reminder from what you told it", "th": "เตือนความจำรายวันจากสิ่งที่คุณเคยบอก"},
        "goal": {"en": "Recall what I asked you to remember about deadlines and answer with the ones due in the next three days.",
                 "th": "ทบทวนสิ่งที่ฉันให้จำเรื่องกำหนดส่ง แล้วตอบเฉพาะที่ครบกำหนดใน 3 วันข้างหน้า"},
        "schedule": {"en": "every day at 07:30", "th": "ทุกวันตอน 07:30"},
        "steps": [("delentia_recall", {"query": "deadline"})],
    },
]


def _gate(tool: str, args: Dict[str, Any], goal: str, policy: Any, plan_first: set) -> Dict[str, str]:
    from rct_control_plane import fdia_policy, plan_approval, sandbox
    from rct_control_plane.governed_autonomous_loop import needs_signature_always
    if tool == "delentia_run_sandboxed_command" and sandbox.classify_command_risk(str(args.get("command", ""))) == "denied":
        return {"gate": "refused", "rule": "floor"}
    kind = plan_approval.action_kind(tool, args)
    if policy is None:
        return {"gate": "asks" if needs_signature_always(tool) else "runs", "rule": "floor"}
    ev = fdia_policy.evaluate(policy, tool, args, context={"goal": goal})
    if ev.needs_signature or needs_signature_always(tool):
        gate = "plan_first" if kind and kind in plan_first else "asks"
        return {"gate": gate, "rule": ev.rule_id}
    if ev.A <= 0.0:
        return {"gate": "refused", "rule": ev.rule_id}
    if kind and kind in plan_first:
        return {"gate": "plan_first", "rule": ev.rule_id}
    return {"gate": "runs", "rule": ev.rule_id}


def build(namespace: str = OWNER_NAMESPACE) -> Dict[str, Any]:
    from rct_control_plane import autonomy, fdia_policy
    error = ""
    try:
        policy, source = fdia_policy.effective_policy()
    except Exception as exc:  # noqa: BLE001 - a broken policy file: the runtime refuses every call (fail closed), and so does the preview
        policy, source, error = None, "broken", str(exc)[:300]
    mode = autonomy.current(namespace)
    plan_first = set() if mode == "strict" else set(getattr(policy, "plan_first", None) or ())
    out = []
    for t in TEMPLATES:
        steps: List[Dict[str, Any]] = []
        for tool, args in t["steps"]:
            g = {"gate": "refused", "rule": "policy file cannot be read"} if error else _gate(tool, args, t["goal"]["en"], policy, plan_first)
            steps.append({"tool": tool, **g})
        out.append({k: t[k] for k in ("id", "workflow", "title", "goal", "schedule")} | {"steps": steps})
    return {"policy_source": source, "policy_error": error, "autonomy_mode": mode, "plan_first": sorted(plan_first), "templates": out}


def template_tools() -> List[str]:
    return sorted({tool for t in TEMPLATES for tool, _ in t["steps"]})


def schedules() -> List[str]:
    return [t["schedule"][lang] for t in TEMPLATES for lang in ("en", "th")]


def by_id(template_id: str) -> Optional[Dict[str, Any]]:
    return next((t for t in TEMPLATES if t["id"] == template_id), None)
