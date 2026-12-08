"""
JITNA Team: what works today and what is coming (Round 120).

The Desk's JITNA Team page shows this list, so a person can see which parts of the team are real now and which
are still being built. It is data, not marketing: every "works" item names the code and the test that prove it,
and every "coming_soon" item names the plan step that will build it. A test fails if a "works" item points at a
module that does not exist, or if a "coming_soon" item claims to be enabled.

Plan: DELENTIA_ROUND120B_JITNA_TEAM_PLAN_HERMES_OPENBOT_REFERENCE_AND_ENDPOINT.md (private), criteria to be
written first in research/JITNA_TEAM_V1_CRITERIA_R120.md before any team code.
"""
from __future__ import annotations

from typing import Any, Dict, List

WORKS = "works"
PREVIEW = "preview"
COMING_SOON = "coming_soon"
STATES = (WORKS, PREVIEW, COMING_SOON)

# The order is the order on the page. `evidence` is a module (for "works") or a plan step (for the rest).
CAPABILITIES: List[Dict[str, Any]] = [
    {"id": "spawn", "state": WORKS, "evidence": "rct_control_plane.jitna_distributor",
     "en": "An agent splits work across subagents (one tool call, up to three goals)",
     "th": "เอเจนต์แบ่งงานให้ subagent ได้ (เรียกเครื่องมือครั้งเดียว ได้สูงสุดสามเป้าหมาย)"},
    {"id": "isolated", "state": WORKS, "evidence": "rct_control_plane.subagent_runner",
     "en": "Each subagent is a separate process in its own git worktree, running the governed loop",
     "th": "subagent แต่ละตัวเป็น process แยก ทำงานใน git worktree ของตัวเอง และผ่านวงจรที่มีการกำกับ"},
    {"id": "signed", "state": WORKS, "evidence": "rct_control_plane.jitna_subagent",
     "en": "Requests and answers are signed JITNA packets; a forged or swapped answer is caught",
     "th": "คำขอและคำตอบเป็นแพ็กเก็ต JITNA ที่ลงลายเซ็น คำตอบปลอมหรือสลับถูกจับได้"},
    {"id": "budget", "state": WORKS, "evidence": "rct_control_plane.budget_share",
     "en": "Subagents share the parent's spending cap and what they spend is charged back",
     "th": "subagent ใช้งบเพดานเดียวกับตัวแม่ และเงินที่ใช้ถูกคิดกลับไปที่ตัวแม่"},
    {"id": "taint", "state": WORKS, "evidence": "rct_control_plane.governed_autonomous_loop",
     "en": "A subagent that read outside text passes that on: its results count as outside text",
     "th": "subagent ที่อ่านข้อความภายนอก ผลของมันถูกนับเป็นข้อความภายนอกด้วย"},
    {"id": "members", "state": COMING_SOON, "evidence": "plan T4",
     "en": "Named team members with a role, instructions and their own memory",
     "th": "สมาชิกทีมที่มีชื่อ บทบาท คำสั่ง และความจำของตัวเอง"},
    {"id": "model_per_member", "state": COMING_SOON, "evidence": "plan T1",
     "en": "A model per member, from the models your rules allow",
     "th": "เลือกโมเดลต่อสมาชิก จากโมเดลที่กฎของคุณอนุญาต"},
    {"id": "own_workspace_writes", "state": COMING_SOON, "evidence": "plan T2",
     "en": "Members write freely in their own workspace; nothing reaches your work from there on its own",
     "th": "สมาชิกเขียนงานได้เต็มที่ในพื้นที่ของตัวเอง แต่ไม่มีอะไรจากพื้นที่นั้นเข้าสู่งานของคุณเอง"},
    {"id": "one_signature_merge", "state": COMING_SOON, "evidence": "plan T3",
     "en": "One signature over the combined changes brings the team's work into yours",
     "th": "ลายเซ็นเดียวบนการเปลี่ยนแปลงที่รวมแล้ว นำงานของทีมเข้าสู่งานของคุณ"},
    {"id": "board", "state": COMING_SOON, "evidence": "plan T5",
     "en": "A team board: each part of the work, who has it, and what waits for you",
     "th": "กระดานงานของทีม: แต่ละส่วนของงาน ใครถืออยู่ และอะไรที่รอคุณ"},
    {"id": "isolated_tests", "state": COMING_SOON, "evidence": "plan T6 (M3)",
     "en": "Members run tests in an isolated sandbox (no network, limited files)",
     "th": "สมาชิกรันเทสต์ใน sandbox ที่แยก (ไม่มีเครือข่าย จำกัดไฟล์)"},
]

# The team becomes "enabled" only when the code for members, per-member models, own-workspace writes and the
# one-signature merge exists and passes its criteria. Until then the Desk shows the page as a preview.
REQUIRED_FOR_ENABLED = ("members", "model_per_member", "own_workspace_writes", "one_signature_merge")


def status() -> Dict[str, Any]:
    """What the Desk's JITNA Team page shows. `enabled` is true only when every required capability works."""
    by_id = {c["id"]: c for c in CAPABILITIES}
    enabled = all(by_id[k]["state"] == WORKS for k in REQUIRED_FOR_ENABLED)
    counts = {s: sum(1 for c in CAPABILITIES if c["state"] == s) for s in STATES}
    return {
        "name": "JITNA Team",
        "brand": "Delentia AI agent runtime",
        "enabled": enabled,
        "stage": "available" if enabled else "coming_soon",
        "counts": counts,
        "capabilities": [dict(c) for c in CAPABILITIES],
        "rule_en": "Members propose; nothing they make becomes part of your work until your rules (A) and your signature allow it.",
        "rule_th": "สมาชิกทีมเป็นผู้เสนอ ไม่มีสิ่งที่พวกเขาทำกลายเป็นส่วนหนึ่งของงานคุณ จนกว่ากฎของคุณ (A) และลายเซ็นของคุณจะอนุญาต",
    }
