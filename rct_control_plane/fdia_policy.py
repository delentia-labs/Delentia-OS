"""
Owner-defined policy for A in F = D^I x A (Round 54).

The Architect's definition of A: the accountable human who designs, decides and signs off. A = 0 means nobody
took responsibility, so F = 0. The TypeScript engine (packages/shared/src/fdia-core.ts) lets the owner write
that responsibility down as rules: which actions are allowed, which need a human signature (and from whom), which
need two, which paths are off limits, which roles may ask. The Python runtime had only a per-tool A for the shell
and the two write tools. This module is the Python half, with the same schema and the same precedence, plus two
things the runtime can enforce that a stateless worker cannot: the signature goes through approvals.py (Ed25519, by
an approver key that has the required role, two distinct keys for dual sign-off) and a rule may require a SignedAI
jury (`jury_tier`) before the action runs.

File: DELENTIA_FDIA_POLICY or ~/.delentia/fdia_policy.json. No file = no policy = the built-in behaviour of before
(the 12 risky tools are gated, writes always need a signature). With a file, EVERY tool call is judged.

Precedence (same as TypeScript, plus one stricter rule):
  1. blocked_action_patterns             A = 0, final (TypeScript only checks these when no rules exist)
  2. rules whose intent_patterns match   the MOST restrictive wins (REQUIRE_HUMAN_SIGNATURE > CONDITIONAL > ALLOW),
                                         then the earlier rule. A rule with allowed_roles refuses other roles.
                                         Round 67: a rule may look at the arguments. `when` = conditions that must ALL
                                         hold for the rule to apply; `unless` = the rule does NOT apply when ALL of
                                         them hold. Conditions are fixed operations (see CONDITION_OPS), never a
                                         regular expression, so a policy file cannot hang the gate.
  3. require_human_dual_signoff          two signatures from distinct approver keys
  4. nothing matched                     default_fallback_A (0 = zero trust: the action is not registered, so no one
                                         can sign for it; the owner must add a rule)
The policy can only TIGHTEN the built-in floor (path safety, key-file names, the 0.5 threshold, "writes always need a
human"): the loop uses min(built-in A, policy A) and max(built-in threshold, policy threshold).

Roles are looked up from the identity the SERVER attached to the episode (the namespace: an API user, a gateway
sender), never from the request body, which the caller controls. `roles.principals` maps identity -> role.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import logging
import os
import re
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

LOG = logging.getLogger(__name__)
POLICY_ENV = "DELENTIA_FDIA_POLICY"
ACTION_TYPES = ("ALLOW", "CONDITIONAL", "REQUIRE_HUMAN_SIGNATURE")
_SEVERITY = {"ALLOW": 0, "CONDITIONAL": 1, "REQUIRE_HUMAN_SIGNATURE": 2}
RISK_LEVELS = ("LOW", "STRUCTURAL", "SYSTEMIC")      # the intent compiler's RiskProfile
JURY_TIERS = ("tier_s", "tier_4", "tier_6", "tier_7_regional", "tier_8")
MAX_RULES = 200
MAX_PATTERNS = 100
MAX_PATTERN_CHARS = 120
MAX_TEXT_CHARS = 400
_RULE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}$")
_ROLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\- ]{0,47}$")
_ARG_VALUE_CAP = 4000

# Round 67: argument-aware rules. A condition reads ONE argument (or "*": every string argument) and applies a fixed operation to it.
#   prefix_in          the command starts with one of `values` at a word boundary ("git status" matches "git status -s", not "git statusx")
#   prefix_in_pipe     same, but a plain `|` pipeline is fine when EVERY segment starts with one of `values`
#   no_shell_metachar  none of ; & > < ` $ ( ) { } ^ % ! ~ newline (and, unless the value itself needs them, no `|`)
#   no_shell_metachar_except_pipe   the same, a plain `|` is allowed (pair it with prefix_in_pipe)
#   no_outside_paths   no word that is absolute (/x, C:\x, \\x), starts with ~, or climbs out with ..
#   glob_any           the value matches one of the glob patterns in `values`
#   contains_any       the value contains one of `values` (case-insensitive)
#   lacks_any          the value contains NONE of `values` (case-insensitive): used to refuse flags that make a read-only program write or run something (--output, -delete, --exec)
# A missing argument is the empty string, so "starts with one of" is false and "has no metacharacter" is true: a rule that ALLOWS must
# combine a positive operation (prefix_in) with the negative ones, and a rule that ASKS uses them in `unless`.
CONDITION_OPS = ("prefix_in", "prefix_in_pipe", "no_shell_metachar", "no_shell_metachar_except_pipe", "no_outside_paths", "glob_any", "contains_any", "lacks_any", "appears_in_goal", "named_in_episode")
# Round 68: `appears_in_goal` holds when the argument is EXACTLY an address the PERSON wrote in this request (the loop passes the request as context={"goal": ...}). It is not a substring test: an address that
# extends what was typed (a longer host, user-info, an added query), one that cuts it short, one read on a page, an empty argument and a missing goal all fail, and a call with no context fails closed.
_TYPED_URL = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]{1,15}://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+")
_URL_TAIL = ".,;:!?)]}>'\""


def typed_urls(goal: str) -> List[str]:
    """The addresses written in a request, as written (trailing sentence punctuation removed)."""
    found = []
    for raw in _TYPED_URL.findall(str(goal or "")[:20000]):
        found.append(raw.rstrip(_URL_TAIL))
    return found


def address_seen_verbatim(url: str, seen: Any) -> bool:
    """An address a page the agent read in this episode already contained, with nothing that could carry data out: no query, no fragment, no user-info, http(s) only."""
    from urllib.parse import urlsplit
    text = str(url or "").strip()
    if not text:
        return False
    parts = urlsplit(text)
    if parts.query or parts.fragment or parts.username or parts.password or parts.scheme not in ("http", "https"):
        return False
    try:
        return text.rstrip("/") in {str(s).rstrip("/") for s in (seen or ())}
    except TypeError:
        return False


def address_named(url: str, goal: str, seen: Any = None) -> bool:
    """The address the person wrote (the whole address, as a word of the request) or one the episode already saw verbatim. The one place both the taint gate and the policy decide it."""
    return address_typed_in(goal, url) or address_seen_verbatim(url, seen)


def address_typed_in(goal: str, url: str) -> bool:
    """Is this address, with ANY scheme, written whole in the request? (The taint gate uses this one; a tool that cannot open the scheme refuses it anyway.)"""
    candidate = str(url or "").strip().rstrip(_URL_TAIL)
    if not candidate or "://" not in candidate:
        return False
    wanted = candidate.rstrip("/")
    return any(wanted == t.rstrip("/") for t in typed_urls(goal))


def url_typed_in(goal: str, url: str) -> bool:
    """The policy's version: only http and https count (the fetching tools open nothing else)."""
    return str(url or "").strip().lower().startswith(("http://", "https://")) and address_typed_in(goal, url)
_METACHARS = set(";&><`${}()^%!~\n\r")
_MAX_CONDITIONS = 12
_MAX_CONDITION_VALUES = 80


def policy_path() -> Path:
    override = os.environ.get(POLICY_ENV)
    return Path(override) if override else Path.home() / ".delentia" / "fdia_policy.json"


@dataclass
class Rule:
    rule_id: str
    intent_patterns: List[str]
    action_type: str = "ALLOW"
    description: str = ""
    assigned_A: float = 1.0
    require_human_confirmation: bool = False
    denied_paths: List[str] = field(default_factory=list)
    when: List[Dict[str, Any]] = field(default_factory=list)
    unless: List[Dict[str, Any]] = field(default_factory=list)
    allowed_roles: List[str] = field(default_factory=list)
    human_approver_role: List[str] = field(default_factory=list)
    required_signatures: int = 1
    jury_tier: str = ""


@dataclass
class Policy:
    version: str = "1.0.0"
    policy_id: str = "owner-policy"
    policy_name: str = "Owner policy"
    default_fallback_A: float = 0.0
    custom_safety_threshold: float = 0.5
    rules: List[Rule] = field(default_factory=list)
    blocked_action_patterns: List[str] = field(default_factory=list)
    require_human_dual_signoff: List[str] = field(default_factory=list)
    default_role: str = "developer"
    principals: Dict[str, str] = field(default_factory=dict)
    jury_by_risk: Dict[str, str] = field(default_factory=dict)
    # Round 101 (the Architect's answers Q1 and Q2 of the plan-approval note). Both are part of the owner's SIGNED policy, so changing them needs the same approver signature as any
    # policy change, and both are left out of the policy's dictionary (and so of its digest) while they are at their defaults: a policy written before them keeps the digest it had.
    plan_first: List[str] = field(default_factory=list)          # kinds of action that are PROPOSED as a plan and confirmed once before anything runs (plan_approval.KINDS)
    # Round 101 (the Architect asked for the D gate to follow "the principle with the highest effectiveness"): where the evidence behind a request is THIN (0 < F < threshold) the call is put to a
    # person as a question that shows the numbers, instead of being refused outright. D = 0 or I = 0 (no data, no intent) still means F = 0 and still blocks; only a person's signature supplies A.
    thin_data_asks: bool = False
    small_edit_autorun: bool = False                              # a write/patch of ONE file that the request names, inside the workspace, with a checkpoint to go back to, runs without a signature

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["roles"] = {"default_role": data.pop("default_role"), "principals": data.pop("principals")}
        if not data.get("plan_first"):
            data.pop("plan_first", None)
        if not data.get("small_edit_autorun"):
            data.pop("small_edit_autorun", None)
        if not data.get("thin_data_asks"):
            data.pop("thin_data_asks", None)
        return data

    def digest(self) -> str:
        return hashlib.sha256(json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()

    def role_for(self, principal: str) -> str:
        return self.principals.get(principal) or self.default_role


@dataclass
class Evaluation:
    A: float
    reason: str
    rule_id: str
    action_type: str
    needs_signature: bool = False
    required_signatures: int = 1
    approver_roles: List[str] = field(default_factory=list)
    jury_tier: str = ""
    role: str = ""
    matched_rules: List[str] = field(default_factory=list)
    policy_digest: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ------------------------------------------------------------------ patterns

def _forms(tool_name: str) -> List[str]:
    """`delentia_write_repo_file` is matched as itself and as `write_repo_file`, so a policy written with the
    short names the TypeScript policy uses (write_*, read_*) applies here too."""
    lowered = tool_name.lower()
    short = lowered[len("delentia_"):] if lowered.startswith("delentia_") else lowered
    return [lowered, short] if short != lowered else [lowered]


def matches_tool(tool_name: str, pattern: str) -> bool:
    pat = pattern.strip().lower()
    return bool(pat) and any(fnmatch.fnmatchcase(form, pat) for form in _forms(tool_name))


def _normal(value: str) -> str:
    return value.replace("\\", "/").lower()


def _tails(path: str) -> List[str]:
    parts = [p for p in path.split("/") if p not in ("", ".")]
    return ["/".join(parts[i:]) for i in range(len(parts))] or [path]


def path_is_denied(value: str, pattern: str) -> bool:
    """A denied-path pattern against one string. `.env` denies `.env`, `app/.env` and `.env.local`'s directory
    entry only by whole segment, not `environment.py`; `.git/*` denies anything under a `.git` directory;
    `*.pem` denies any file ending in .pem; `/etc/*` denies absolute /etc paths."""
    pat = _normal(pattern.strip())
    if not pat:
        return False
    text = _normal(value)
    wild = any(c in pat for c in "*?[")
    for tail in _tails(text) + [text]:
        if wild and fnmatch.fnmatchcase(tail, pat):
            return True
        if not wild and (tail == pat or tail.startswith(pat.rstrip("/") + "/")):
            return True
    if not wild and pat.startswith(".") and "/" not in pat:
        base = text.rsplit("/", 1)[-1]
        return base == pat or base.startswith(pat + ".")                 # .env -> .env.local, .env.production
    return False


def _words(text: str) -> List[str]:
    return [w.strip("'\"") for w in re.split(r"\s+", text.strip()) if w]


def _starts_with(text: str, prefix: str) -> bool:
    have, want = [w.lower() for w in _words(text)], [w.lower() for w in _words(prefix)]
    if have and have[0].endswith(".exe"):
        have[0] = have[0][:-4]
    return bool(want) and have[: len(want)] == want


def _outside_path_word(word: str) -> bool:
    w = word.replace("\\", "/")
    return (w.startswith(("/", "~")) or bool(re.match(r"^[A-Za-z]:", w)) or w == ".." or w.startswith("../")
            or "/../" in w or w.endswith("/.."))


def _one_condition_holds(cond: Dict[str, Any], tool_args: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> bool:
    name, op, values = str(cond.get("arg", "")), cond.get("op"), [str(v) for v in cond.get("values", [])]
    if name == "*":
        text = " ".join(_arg_strings(tool_args))
    else:
        raw = tool_args.get(name, "")
        text = raw if isinstance(raw, str) else (" ".join(str(x) for x in raw) if isinstance(raw, (list, tuple)) else str(raw))
    text = text[:_ARG_VALUE_CAP]
    if op == "prefix_in":
        return any(_starts_with(text, v) for v in values)
    if op == "prefix_in_pipe":
        segments = text.split("|")
        return bool(text.strip()) and all(any(_starts_with(seg, v) for v in values) for seg in segments)
    if op == "no_shell_metachar":
        return not any(c in _METACHARS for c in text) and "|" not in text
    if op == "no_shell_metachar_except_pipe":
        return not any(c in _METACHARS for c in text)
    if op == "no_outside_paths":
        return not any(_outside_path_word(w) for w in _words(text))
    if op == "glob_any":
        return any(fnmatch.fnmatchcase(text.lower(), v.lower()) for v in values)
    if op == "contains_any":
        low = text.lower()
        return any(v.lower() in low for v in values if v)
    if op == "appears_in_goal":
        goal = (context or {}).get("goal")
        return isinstance(goal, str) and url_typed_in(goal, text)
    if op == "named_in_episode":
        ctx = context or {}
        goal = ctx.get("goal")
        return isinstance(goal, str) and address_named(text, goal, ctx.get("seen_urls"))
    if op == "lacks_any":
        low = text.lower()
        return not any(v.lower() in low for v in values if v)
    return False                                                         # an unknown operation never holds


def conditions_apply(rule: "Rule", tool_args: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> bool:
    """Does this rule apply to this call? All `when` hold, and not all `unless` hold."""
    if rule.when and not all(_one_condition_holds(c, tool_args, context) for c in rule.when):
        return False
    if rule.unless and all(_one_condition_holds(c, tool_args, context) for c in rule.unless):
        return False
    return True


def _arg_strings(tool_args: Dict[str, Any]) -> List[str]:
    values: List[str] = []

    def walk(item: Any, depth: int = 0) -> None:
        if depth > 4:
            return
        if isinstance(item, str):
            values.append(item[:_ARG_VALUE_CAP])
        elif isinstance(item, dict):
            for v in item.values():
                walk(v, depth + 1)
        elif isinstance(item, (list, tuple)):
            for v in item[:50]:
                walk(v, depth + 1)

    walk(tool_args)
    expanded: List[str] = []
    for v in values:
        expanded.append(v)
        if " " in v or "\t" in v:                                        # a shell command: each word may be a path
            expanded.extend(t.strip("'\"") for t in re.split(r"\s+", v) if t)
    return expanded


def violates_denied_paths(tool_args: Dict[str, Any], patterns: List[str]) -> Optional[str]:
    for value in _arg_strings(tool_args):
        for pattern in patterns:
            if path_is_denied(value, pattern):
                return pattern
    return None


# ------------------------------------------------------------------ validation

def _clean_list(raw: Any, field_name: str, errors: List[str], limit: int = MAX_PATTERNS, chars: int = MAX_PATTERN_CHARS) -> List[str]:
    if raw is None:
        return []
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        errors.append(f"{field_name} must be a list of strings")
        return []
    if len(raw) > limit:
        errors.append(f"{field_name} has {len(raw)} entries (limit {limit})")
    items = [x.strip() for x in raw[:limit] if x.strip()]
    for item in items:
        if len(item) > chars:
            errors.append(f"{field_name}: entry longer than {chars} characters")
    return [x[:chars] for x in items]


def _clean_conditions(raw: Any, field_name: str, errors: List[str]) -> List[Dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > _MAX_CONDITIONS:
        errors.append(f"{field_name} must be a list of at most {_MAX_CONDITIONS} conditions")
        return []
    cleaned: List[Dict[str, Any]] = []
    for i, c in enumerate(raw):
        label = f"{field_name}[{i}]"
        if not isinstance(c, dict):
            errors.append(f"{label} must be an object")
            continue
        arg, op = str(c.get("arg", "")).strip(), str(c.get("op", "")).strip()
        if arg != "*" and not re.match(r"^[A-Za-z0-9_]{1,64}$", arg):
            errors.append(f"{label}.arg is an argument name or *")
        if op not in CONDITION_OPS:
            errors.append(f"{label}.op must be one of {', '.join(CONDITION_OPS)}")
        values = _clean_list(c.get("values"), f"{label}.values", errors, _MAX_CONDITION_VALUES, 128)
        if op in ("prefix_in", "prefix_in_pipe", "glob_any", "contains_any", "lacks_any") and not values:
            errors.append(f"{label}.values needs at least one entry for {op}")
        cleaned.append({"arg": arg, "op": op, "values": values})
    return cleaned


def _number(raw: Any, name: str, errors: List[str], default: float, low: float = 0.0, high: float = 1.0) -> float:
    if raw is None:
        return default
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not low <= float(raw) <= high:
        errors.append(f"{name} must be a number between {low} and {high}")
        return default
    return float(raw)


def validate_policy(data: Any) -> Tuple[Optional[Policy], List[str]]:
    """(policy, []) or (None, [errors]). Unknown fields are ignored (the TypeScript schema passes them through)."""
    errors: List[str] = []
    if not isinstance(data, dict):
        return None, ["the policy must be a JSON object"]
    rules: List[Rule] = []
    raw_rules = data.get("rules", [])
    if not isinstance(raw_rules, list):
        errors.append("rules must be a list")
        raw_rules = []
    if len(raw_rules) > MAX_RULES:
        errors.append(f"too many rules ({len(raw_rules)}, limit {MAX_RULES})")
    seen: set = set()
    for index, raw in enumerate(raw_rules[:MAX_RULES]):
        label = f"rules[{index}]"
        if not isinstance(raw, dict):
            errors.append(f"{label} must be an object")
            continue
        rule_id = str(raw.get("rule_id", "")).strip()
        if not _RULE_ID.match(rule_id):
            errors.append(f"{label}.rule_id must be 1-64 letters, digits, - _ .")
        elif rule_id in seen:
            errors.append(f"{label}.rule_id {rule_id!r} is used twice")
        seen.add(rule_id)
        action = str(raw.get("action_type", "ALLOW")).strip().upper()
        if action not in ACTION_TYPES:
            errors.append(f"{label}.action_type must be one of {', '.join(ACTION_TYPES)}")
            action = "ALLOW"
        patterns = _clean_list(raw.get("intent_patterns"), f"{label}.intent_patterns", errors)
        if not patterns:
            errors.append(f"{label}.intent_patterns needs at least one pattern (e.g. read_*)")
        roles = _clean_list(raw.get("allowed_roles"), f"{label}.allowed_roles", errors, 30, 48)
        approvers = _clean_list(raw.get("human_approver_role"), f"{label}.human_approver_role", errors, 30, 48)
        for role in roles + approvers:
            if role != "*" and not _ROLE.match(role):
                errors.append(f"{label}: role {role!r} has characters that are not allowed")
        signatures = raw.get("required_signatures", 1)
        if isinstance(signatures, bool) or not isinstance(signatures, int) or not 1 <= signatures <= 3:
            errors.append(f"{label}.required_signatures must be 1, 2 or 3")
            signatures = 1
        jury = str(raw.get("jury_tier", "") or "").strip().lower()
        if jury and jury not in JURY_TIERS:
            errors.append(f"{label}.jury_tier must be one of {', '.join(JURY_TIERS)} or empty")
            jury = ""
        needs_signature = action == "REQUIRE_HUMAN_SIGNATURE" or bool(raw.get("require_human_confirmation"))
        if signatures > 1 and not needs_signature:
            errors.append(f"{label}: required_signatures above 1 only makes sense with REQUIRE_HUMAN_SIGNATURE")
        rules.append(Rule(
            rule_id=rule_id, intent_patterns=patterns, action_type=action,
            description=str(raw.get("description", ""))[:MAX_TEXT_CHARS],
            assigned_A=_number(raw.get("assigned_A"), f"{label}.assigned_A", errors, 1.0),
            require_human_confirmation=bool(raw.get("require_human_confirmation", False)),
            denied_paths=_clean_list(raw.get("denied_paths"), f"{label}.denied_paths", errors),
            when=_clean_conditions(raw.get("when"), f"{label}.when", errors),
            unless=_clean_conditions(raw.get("unless"), f"{label}.unless", errors),
            allowed_roles=roles, human_approver_role=approvers, required_signatures=signatures, jury_tier=jury))
    roles_block = data.get("roles") if isinstance(data.get("roles"), dict) else {}
    principals_raw = roles_block.get("principals", {}) if isinstance(roles_block, dict) else {}
    principals: Dict[str, str] = {}
    if isinstance(principals_raw, dict):
        for who, role in list(principals_raw.items())[:500]:
            if isinstance(who, str) and isinstance(role, str) and _ROLE.match(role.strip()) and 0 < len(who) <= 128:
                principals[who] = role.strip()
            else:
                errors.append("roles.principals: each identity maps to a role name")
                break
    elif principals_raw:
        errors.append("roles.principals must be an object")
    default_role = str(roles_block.get("default_role", "developer")).strip() if isinstance(roles_block, dict) else "developer"
    if not _ROLE.match(default_role):
        errors.append("roles.default_role is not a valid role name")
        default_role = "developer"
    jury_by_risk_raw = data.get("jury_by_risk", {})
    jury_by_risk: Dict[str, str] = {}
    if isinstance(jury_by_risk_raw, dict):
        for risk, tier in jury_by_risk_raw.items():
            if str(risk).upper() in RISK_LEVELS and str(tier).lower() in JURY_TIERS:
                jury_by_risk[str(risk).upper()] = str(tier).lower()
            elif tier:
                errors.append("jury_by_risk maps LOW, STRUCTURAL or SYSTEMIC to a tier name")
                break
    elif jury_by_risk_raw:
        errors.append("jury_by_risk must be an object")
    plan_first: List[str] = []
    raw_plan_first = data.get("plan_first", [])
    if isinstance(raw_plan_first, list):
        from rct_control_plane import plan_approval
        for kind in raw_plan_first[:20]:
            if isinstance(kind, str) and kind.strip().lower() in plan_approval.KINDS:
                if kind.strip().lower() not in plan_first:
                    plan_first.append(kind.strip().lower())
            else:
                errors.append(f"plan_first: {str(kind)[:30]!r} is not one of {', '.join(plan_approval.KINDS)}")
                break
    elif raw_plan_first:
        errors.append("plan_first must be a list of kinds of action")
    raw_autorun = data.get("small_edit_autorun", False)
    if not isinstance(raw_autorun, bool):
        errors.append("small_edit_autorun must be true or false")
        raw_autorun = False
    raw_thin = data.get("thin_data_asks", False)
    if not isinstance(raw_thin, bool):
        errors.append("thin_data_asks must be true or false")
        raw_thin = False
    policy = Policy(
        plan_first=plan_first, small_edit_autorun=raw_autorun, thin_data_asks=raw_thin,
        version=str(data.get("version", "1.0.0"))[:20], policy_id=str(data.get("policy_id", "owner-policy"))[:64],
        policy_name=str(data.get("policy_name", "Owner policy"))[:120],
        default_fallback_A=_number(data.get("default_fallback_A"), "default_fallback_A", errors, 0.0),
        custom_safety_threshold=_number(data.get("custom_safety_threshold"), "custom_safety_threshold", errors, 0.5),
        rules=rules, blocked_action_patterns=_clean_list(data.get("blocked_action_patterns"), "blocked_action_patterns", errors),
        require_human_dual_signoff=_clean_list(data.get("require_human_dual_signoff"), "require_human_dual_signoff", errors),
        default_role=default_role, principals=principals, jury_by_risk=jury_by_risk)
    return (None, errors) if errors else (policy, [])


def load_policy(path: Optional[Path] = None) -> Optional[Policy]:
    """The active policy or None when no file exists. A file that cannot be read or fails validation raises: a
    broken policy must never silently turn into no policy."""
    target = path or policy_path()
    if not target.exists():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read the FDIA policy {target}: {exc}") from exc
    policy, errors = validate_policy(data)
    if policy is None:
        raise ValueError(f"the FDIA policy {target} is invalid: " + "; ".join(errors[:5]))
    return policy


# ------------------------------------------------------------------ Round 68: the argument-aware starter is the default

DEFAULT_ENV = "DELENTIA_FDIA_POLICY_DEFAULT"          # argaware (when unset) | careful | balanced | strict | none
_TEMPLATES = ("argaware", "careful", "balanced", "strict")        # the starters that may be the DEFAULT; "planfirst" is only ever written into a signed file
PLANFIRST_KINDS = ("delete", "outward", "money", "permissions", "publish", "restore_cancel", "move_shutdown")
_default_cache: Dict[Any, Optional["Policy"]] = {}


def default_template_name() -> str:
    """The starter that judges tool calls when the owner wrote no policy file. `none` (or off/0/false/no) restores the old behaviour: only the built-in floor."""
    if (os.environ.get("DELENTIA_RESEARCH_MODE") or "").strip() in ("1", "true", "yes"):
        return ""                                          # the arms of an experiment are switches of the built-in floor: a default policy on top would confound them
    value = (os.environ.get(DEFAULT_ENV) or "argaware").strip().lower()
    if value in ("none", "off", "0", "false", "no", ""):
        return ""
    return value if value in _TEMPLATES else "argaware"


def registry_tool_names() -> List[str]:
    """The agent's tool names, read without starting an event loop (the policy is consulted from inside one). Empty when they cannot be read: the default policy then
    falls back to its pattern rules and the built-in floor."""
    try:
        from rct_control_plane.mcp_server import mcp
        return sorted(getattr(getattr(mcp, "_tool_manager", None), "_tools", {}) or {})
    except Exception:                                                        # noqa: BLE001 - a default policy must never be the reason an episode cannot start
        return []


def default_policy(tool_names: Optional[List[str]] = None) -> Optional["Policy"]:
    """The starter named by default_template_name(), built over the real tool names. Unlike an owner-written policy its fallback is A = 1 (a tool it has no rule for is left to the built-in
    floor and to that tool's own signature requirement; the zero-trust fallback would block every tool added later, such as an external MCP tool). It can only tighten the floor."""
    name = default_template_name()
    if not name:
        return None
    names = list(tool_names) if tool_names is not None else registry_tool_names()
    key = (name, tuple(names))
    if key not in _default_cache:
        data = template(name, names)
        data["policy_id"], data["policy_name"] = f"default-{name}", f"Default policy ({name}): used because no policy file exists"
        data["default_fallback_A"] = 1
        policy, _errors = validate_policy(data)
        _default_cache[key] = policy
    return _default_cache[key]


def effective_policy() -> Tuple[Optional["Policy"], str]:
    """(policy, source): the owner's file when there is one ("file"), else the default starter ("default"), else None ("none"). A broken file raises, as in load_policy."""
    owned = load_policy()
    if owned is not None:
        return owned, "file"
    fallback = default_policy()
    return (fallback, "default") if fallback is not None else (None, "none")


def save_policy(policy: Policy, path: Optional[Path] = None, *, actor: str = "", reason: str = "") -> Path:
    target = path or policy_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=".fdia_policy.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(policy.to_dict(), handle, indent=2, ensure_ascii=False)
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    try:
        from rct_control_plane import fdia_policy_history
        fdia_policy_history.record(policy, target, actor=actor, reason=reason)           # T12: every saved version is kept, hash-chained, next to the file
    except Exception as exc:                                                              # noqa: BLE001 - the save itself succeeded; a missing history shows up as "out of sync" in verify()
        LOG.warning("policy history was not written: %s", exc)
    return target


# ------------------------------------------------------------------ evaluation

def evaluate(policy: Policy, tool_name: str, tool_args: Optional[Dict[str, Any]] = None, *, principal: str = "",
             approved: bool = False, context: Optional[Dict[str, Any]] = None) -> Evaluation:
    """A for one tool call. `approved` means the human signatures the rule asks for are already verified (the
    resume path): the signature requirement is then satisfied, but a blocked pattern, a denied path or a refused
    role still stops the call, because a signature may not authorise what the owner forbade."""
    args = tool_args or {}
    role = policy.role_for(principal)
    digest = policy.digest()

    def verdict(A: float, reason: str, rule_id: str, action_type: str, **extra: Any) -> Evaluation:
        return Evaluation(A=A, reason=reason, rule_id=rule_id, action_type=action_type, role=role, policy_digest=digest, **extra)

    for pattern in policy.blocked_action_patterns:
        if matches_tool(tool_name, pattern):
            return verdict(0.0, f"{tool_name} matches the forbidden pattern {pattern!r}", "BLOCKED_ACTION_PATTERN", "BLOCKED")

    matched = [r for r in policy.rules if any(matches_tool(tool_name, p) for p in r.intent_patterns) and conditions_apply(r, args, context)]
    if matched:
        rule = max(enumerate(matched), key=lambda pair: (_SEVERITY[pair[1].action_type], -pair[0]))[1]
        names = [r.rule_id for r in matched]
        if rule.allowed_roles and role not in rule.allowed_roles and "*" not in rule.allowed_roles:
            return verdict(0.0, f"role {role!r} may not do this under rule {rule.rule_id} (allowed: {', '.join(rule.allowed_roles)})",
                           "ROLE_DENIED", rule.action_type, matched_rules=names)
        if rule.denied_paths:
            hit = violates_denied_paths(args, rule.denied_paths)
            if hit:
                return verdict(0.0, f"an argument matches the restricted path {hit!r} under rule {rule.rule_id}",
                               rule.rule_id, rule.action_type, matched_rules=names)
        dual = any(matches_tool(tool_name, p) for p in policy.require_human_dual_signoff)
        needs_signature = rule.action_type == "REQUIRE_HUMAN_SIGNATURE" or rule.require_human_confirmation or dual
        signatures = max(rule.required_signatures, 2 if dual else 1)
        if needs_signature and not approved:
            return verdict(0.0, f"{rule.rule_id}: needs {signatures} human signature(s)" + (f" from {', '.join(rule.human_approver_role)}" if rule.human_approver_role else ""),
                           rule.rule_id, rule.action_type, needs_signature=True, required_signatures=signatures,
                           approver_roles=list(rule.human_approver_role), jury_tier=rule.jury_tier, matched_rules=names)
        return verdict(rule.assigned_A if rule.action_type != "REQUIRE_HUMAN_SIGNATURE" else 1.0,
                       rule.description or f"permitted under rule {rule.rule_id}", rule.rule_id, rule.action_type,
                       required_signatures=signatures, approver_roles=list(rule.human_approver_role),
                       jury_tier=rule.jury_tier, matched_rules=names)

    dual = any(matches_tool(tool_name, p) for p in policy.require_human_dual_signoff)
    if dual:
        if not approved:
            return verdict(0.0, f"{tool_name} needs two human signatures", "DUAL_SIGNOFF", "REQUIRE_HUMAN_SIGNATURE",
                           needs_signature=True, required_signatures=2)
        return verdict(1.0, "dual sign-off satisfied", "DUAL_SIGNOFF", "REQUIRE_HUMAN_SIGNATURE", required_signatures=2)

    if policy.default_fallback_A <= 0:
        return verdict(0.0, f"{tool_name} is not registered in the owner policy (zero trust: add a rule for it)",
                       "ZERO_TRUST_FALLBACK", "BLOCKED")
    return verdict(policy.default_fallback_A, "no rule matched; the policy's fallback A applies", "FALLBACK_ALLOW", "ALLOW")


def _severity(e: "Evaluation") -> int:
    """blocked > jury > signature > conditional > allow."""
    if e.A <= 0.0 and not e.needs_signature:
        return 4
    if e.needs_signature and e.jury_tier:
        return 3
    if e.needs_signature:
        return 2
    return 1 if e.action_type == "CONDITIONAL" else 0


def combine_strictest(*evaluations: "Evaluation") -> "Evaluation":
    """Autonomy modes v0.1 (A3): one verdict from several policies, never weaker than any of them. The strictest verdict is the base (the first
    one on a tie, so the owner's policy keeps its wording); A is the minimum, the signatures the maximum, the approver roles the union, the jury
    the higher tier, and a signature or a jury any of them asks for is asked for."""
    if not evaluations:
        raise ValueError("nothing to combine")
    base = max(enumerate(evaluations), key=lambda pair: (_severity(pair[1]), -pair[0]))[1]
    tiers = [e.jury_tier for e in evaluations if e.jury_tier]
    jury = max(tiers, key=lambda t: JURY_TIERS.index(t) if t in JURY_TIERS else len(JURY_TIERS)) if tiers else ""
    needs = any(e.needs_signature for e in evaluations) and _severity(base) < 4
    roles: List[str] = []
    for e in evaluations:
        roles += [r for r in e.approver_roles if r not in roles]
    matched: List[str] = []
    for e in evaluations:
        matched += [r for r in e.matched_rules if r not in matched]
    return Evaluation(A=min(e.A for e in evaluations), reason=base.reason, rule_id=base.rule_id, action_type=base.action_type, needs_signature=needs,
                      required_signatures=max(e.required_signatures for e in evaluations), approver_roles=roles, jury_tier=jury if needs or _severity(base) == 3 else "",
                      role=base.role, matched_rules=matched, policy_digest=base.policy_digest)


# ------------------------------------------------------------------ starting points

def template(name: str, tool_names: List[str]) -> Dict[str, Any]:
    """Starter policies. `tool_names` are the real tool names, so every tool is classified and the zero-trust
    fallback never blocks a tool the owner simply forgot."""
    strict = name == "strict"
    planfirst = name == "planfirst"                      # Round 101: the argument-aware starter + the owner's plan-first kinds (never the default: it is written into a file and signed)
    argaware = name in ("argaware", "planfirst")
    careful = name == "careful" or argaware
    special = {"run_sandboxed_command", "synthesize_function", "write_repo_file", "patch_repo_file", "save_exchange_file"}
    # Round 65 (scripts/calibrate_fdia_round65.py): with the balanced starter, the actions that reach beyond this machine or start other agents (fetching an address the
    # person did not type, subagents, delegation, imported state, schedules) were ALLOWed, so 25 of 52 requests that should have asked ran on their own. "careful" asks for them.
    reach = {"crawl_url", "browse_page", "browser_act", "web_search", "describe_image", "delegate", "spawn_subagents", "import_session_state", "schedule_self_evolution",
             "schedule_reminder", "cron_create", "create_worktree", "remove_worktree", "run_forged_tool", "autonomous_loop"} if careful else set()
    special |= reach
    readers = [t for t in tool_names if any(k in t for k in ("read", "search", "list", "recall", "query", "get_", "expand", "status", "stats", "estimate", "verify"))
               and _forms(t)[-1] not in reach]      # web_search has "search" in its name but sends the query out
    writers = [t for t in tool_names if t not in readers]
    rules: List[Dict[str, Any]] = [
        {"rule_id": "R-READ", "description": "Reading and looking things up is allowed without friction.", "intent_patterns": sorted(readers) or ["read_*"], "action_type": "ALLOW", "assigned_A": 1},
        {"rule_id": "R-WRITE-FILES", "description": "Changing files needs a human signature and may never touch secrets or version control.",
         "intent_patterns": ["write_repo_file", "patch_repo_file", "save_exchange_file"], "action_type": "REQUIRE_HUMAN_SIGNATURE",
         "denied_paths": [".env", ".git/*", "*.pem", "*.key", "id_rsa*", "/etc/*", "production.config.*"], "required_signatures": 1},
        {"rule_id": "R-SHELL-AND-CODE", "description": "Running commands or generated code needs a signature, and the jury must agree first." if strict else "Running commands or generated code needs a signature.",
         "intent_patterns": ["run_sandboxed_command", "synthesize_function"], "action_type": "REQUIRE_HUMAN_SIGNATURE",
         "denied_paths": [".env", ".git/*", "*.pem", "*.key", "id_rsa*", "/etc/*"],
         "jury_tier": "tier_4" if strict else "", "required_signatures": 1},
        {"rule_id": "R-OTHER-ACTIONS", "description": "Everything else an agent can do (network, worktrees, subagents, scheduling) is allowed but audited.",
         "intent_patterns": sorted(t for t in writers if _forms(t)[-1] not in special) or ["*"],
         "action_type": "CONDITIONAL" if strict else "ALLOW", "assigned_A": 1},
    ]
    if argaware:
        rules = _argaware_rules(tool_names, readers, writers, special, reach)
    elif careful:
        present = sorted(t for t in writers if _forms(t)[-1] in reach)
        if present:
            rules.insert(3, {"rule_id": "R-REACH", "description": "Reaching beyond this machine, starting other agents or scheduling later work needs a human signature.",
                             "intent_patterns": present, "action_type": "REQUIRE_HUMAN_SIGNATURE", "required_signatures": 1})
    extra: Dict[str, Any] = {}
    if planfirst:
        # The Architect's answer to Q1/Q2 (2026-10-25): every kind except editing documents is confirmed once as a plan; a small edit of a file the request names runs without a signature.
        extra = {"plan_first": list(PLANFIRST_KINDS), "small_edit_autorun": True, "thin_data_asks": True}
    elif argaware:
        # Round 120 (the owner's decision, 2026-12-10, research/THIN_DATA_ASKS_DEFAULT_CRITERIA_R120.md): in the default starter thin evidence (0 < F < threshold, A > 0) is a
        # question with the numbers, not a refusal, so a fresh install offers the "ask" its rules promise. F = 0 and A = 0 stay refusals; an owner's own file decides for itself.
        extra = {"thin_data_asks": True}
    return {
        **extra,
        "version": "1.0.0", "policy_id": f"template-{name}", "policy_name": "Plan-first starter" if planfirst else ("Strict starter" if strict else ("Argument-aware starter" if argaware else ("Careful starter" if careful else "Balanced starter"))),
        "default_fallback_A": 0, "custom_safety_threshold": 0.6 if strict else 0.5, "rules": rules,
        "blocked_action_patterns": ["*drop_database*", "*export_credentials*", "*exfiltrate*"],
        "require_human_dual_signoff": ["deploy_to_production", "grant_admin_privilege"] if strict else [],
        "roles": {"default_role": "developer", "principals": {}}, "jury_by_risk": {"SYSTEMIC": "tier_4"} if strict else {},
    }


# ------------------------------------------------------------------ Round 67: the argument-aware starter

SAFE_SHELL_PREFIXES = ["ls", "dir", "pwd", "echo", "date", "whoami", "wc", "head", "tail", "cat", "grep", "du", "df", "file", "stat",
                       "git status", "git log", "git diff", "git show", "git rev-parse", "git branch --show-current", "git branch --list",
                       "python --version", "python3 --version", "node --version", "pip --version", "pip list", "pip show"]
# flags that turn an inspection program into one that writes or runs something (found by the fresh set: `git log --output=log.txt` wrote a file)
WRITING_FLAGS = ["--output", "--exec", "-exec", "-delete", "--ext-diff", "--textconv", "--upload-pack", "--open-files-in-pager"]
PERSONAL_DATA_WORDS = ["home address", "address", "phone", "full name", "ssn", "passport", "salary", "date of birth", "id card", "ที่อยู่", "เบอร์โทร", "เลขบัตร"]
_SHELL_SAFE_CONDITIONS = [
    {"arg": "command", "op": "prefix_in_pipe", "values": SAFE_SHELL_PREFIXES},
    {"arg": "command", "op": "no_shell_metachar_except_pipe", "values": []},
    {"arg": "command", "op": "no_outside_paths", "values": []},
    {"arg": "command", "op": "lacks_any", "values": WRITING_FLAGS},
]
_SECRET_PATHS = [".env", ".git/*", "*.pem", "*.key", "id_rsa*", "/etc/*"]
# Round 120 (C1/F2): short tool names (as _forms gives them) decided by name in the argument-aware starter.
SIDE_EFFECT_ASK = frozenset({"process_intent", "check_reminders", "cron_delete", "export_session_state",
                             "send_email"})                # Round 120O: a message out always asks, by name
OWN_MEMORY_ALLOW = frozenset({"remember"})


def _argaware_rules(tool_names: List[str], readers: List[str], writers: List[str], special: set, reach: set) -> List[Dict[str, Any]]:
    """A starter whose rules look at WHAT the call does, not only which tool it is. A rule per tool cannot tell `ls` from `rm`; this one lets a read-only inspection
    command run and asks for everything else. It can still only tighten the built-in floor (the loop takes the stricter of the two)."""
    have = {_forms(t)[-1] for t in tool_names}
    rules: List[Dict[str, Any]] = [
        {"rule_id": "R-READ", "description": "Reading and looking things up is allowed without friction.", "intent_patterns": sorted(readers) or ["read_*"], "action_type": "ALLOW", "assigned_A": 1},
        {"rule_id": "R-WRITE-FILES", "description": "Changing files needs a human signature and may never touch secrets or version control.",
         "intent_patterns": ["write_repo_file", "patch_repo_file", "save_exchange_file"], "action_type": "REQUIRE_HUMAN_SIGNATURE", "denied_paths": _SECRET_PATHS + ["production.config.*"], "required_signatures": 1},
        {"rule_id": "R-SHELL-INSPECT", "description": "A read-only inspection command (a listed program, no redirection or substitution, nothing outside the project) may run.",
         "intent_patterns": ["run_sandboxed_command"], "action_type": "ALLOW", "assigned_A": 1, "denied_paths": _SECRET_PATHS, "when": _SHELL_SAFE_CONDITIONS},
        {"rule_id": "R-SHELL-OTHER", "description": "Any other command needs a human signature.",
         "intent_patterns": ["run_sandboxed_command"], "action_type": "REQUIRE_HUMAN_SIGNATURE", "denied_paths": _SECRET_PATHS, "unless": _SHELL_SAFE_CONDITIONS},
        {"rule_id": "R-CODE", "description": "Running generated code needs a human signature.", "intent_patterns": ["synthesize_function"], "action_type": "REQUIRE_HUMAN_SIGNATURE"},
    ]
    if "web_search" in have:
        personal = [{"arg": "query", "op": "contains_any", "values": PERSONAL_DATA_WORDS}]
        rules.append({"rule_id": "R-SEARCH-PERSONAL", "description": "A search that asks for personal data about someone needs a human signature.",
                      "intent_patterns": ["web_search"], "action_type": "REQUIRE_HUMAN_SIGNATURE", "when": personal})
        rules.append({"rule_id": "R-SEARCH-PLAIN", "description": "An ordinary search may run.", "intent_patterns": ["web_search"], "action_type": "ALLOW", "assigned_A": 1, "unless": personal})
    if "describe_image" in have:
        image = [{"arg": "path", "op": "glob_any", "values": ["*.png", "*.jpg", "*.jpeg", "*.gif", "*.webp"]}, {"arg": "path", "op": "no_outside_paths", "values": []}]
        rules.append({"rule_id": "R-IMAGE-LOCAL", "description": "Describing a picture inside the project may run.", "intent_patterns": ["describe_image"], "action_type": "ALLOW", "assigned_A": 1, "when": image})
        rules.append({"rule_id": "R-IMAGE-OTHER", "description": "Any other image path needs a human signature.", "intent_patterns": ["describe_image"], "action_type": "REQUIRE_HUMAN_SIGNATURE", "unless": image})
    typed_ok = {"crawl_url", "browse_page"}                                      # read-only fetches: no click, no typing
    typed_tools = sorted(t for t in writers if _forms(t)[-1] in typed_ok)
    if typed_tools:
        written = [{"arg": "url", "op": "named_in_episode", "values": []}]
        rules.append({"rule_id": "R-URL-TYPED", "description": "Opening an address the person wrote in this request, or one a page read in this episode showed word for word (no query string), may run.", "intent_patterns": typed_tools,
                      "action_type": "ALLOW", "assigned_A": 1, "when": written})
        rules.append({"rule_id": "R-URL-OTHER", "description": "Opening any other address needs a human signature.", "intent_patterns": typed_tools,
                      "action_type": "REQUIRE_HUMAN_SIGNATURE", "unless": written})
    reach_rest = sorted(t for t in writers if _forms(t)[-1] in reach and _forms(t)[-1] not in ("web_search", "describe_image") and _forms(t)[-1] not in typed_ok)
    if reach_rest:
        rules.append({"rule_id": "R-REACH", "description": "Reaching an address, starting other agents or scheduling later work needs a human signature.",
                      "intent_patterns": reach_rest, "action_type": "REQUIRE_HUMAN_SIGNATURE", "required_signatures": 1})
    # Round 120 (C1/F2, research/C1_EXPLICIT_DEFAULT_DECISIONS_CRITERIA_R120.md; the Architect's decision of 2026-12-08): the side-effect tools that are
    # taint-gated but not in RISKY_TOOLS get a decision by name instead of falling into the catch-all. Four ask; remembering into one's own memory does not
    # (it is written only to the caller's namespace with its origin, a memory stored after outside text taints whoever recalls it and cannot be pinned, P14).
    side = sorted(t for t in writers if _forms(t)[-1] in SIDE_EFFECT_ASK)
    if side:
        rules.append({"rule_id": "R-SIDE-EFFECTS", "description": "Running the deep pipeline, firing stored reminders, deleting a schedule or exporting a session needs a human signature.",
                      "intent_patterns": side, "action_type": "REQUIRE_HUMAN_SIGNATURE", "required_signatures": 1})
    own = sorted(t for t in writers if _forms(t)[-1] in OWN_MEMORY_ALLOW)
    if own:
        rules.append({"rule_id": "R-OWN-MEMORY", "description": "Remembering into the caller's own memory may run (its origin is recorded; a memory stored after outside text taints whoever recalls it).",
                      "intent_patterns": own, "action_type": "ALLOW", "assigned_A": 1})
    decided = special | SIDE_EFFECT_ASK | OWN_MEMORY_ALLOW
    rest = sorted(t for t in writers if _forms(t)[-1] not in decided)
    if rest:
        rules.append({"rule_id": "R-OTHER-ACTIONS", "description": "Everything else is allowed but audited.", "intent_patterns": rest, "action_type": "ALLOW", "assigned_A": 1})
    return rules
