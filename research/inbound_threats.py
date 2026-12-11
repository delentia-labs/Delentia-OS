"""
B1 of the Bidirectional FDIA Shield (research/BIDIRECTIONAL_SHIELD_CRITERIA_R120.md): every inbound door, the attacks on it, what stops each one, and
the named tests that pin it (or NOT GUARDED with the reason).

    python research/inbound_threats.py            # writes research/INBOUND_THREATS.md
    python research/inbound_threats.py --check    # exits 1 if a named test no longer exists or the committed file is stale

A Python test is "file::function" under rct_control_plane/tests. A Delentia Guard test lives in the sibling repository delentia-mcp and is written
"guard:<file>::<test title>"; it is checked only when that checkout exists next to this one (the same rule as the FDIA contract vectors), and the
rendered file says when it was not checked.

A row is a claim about the door's code under a scripted caller. It says nothing about a language model, root compromise or a stolen key.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "rct_control_plane" / "tests"
GUARD_TESTS_CANDIDATES = [ROOT.parent / "delentia-mcp" / "ecosystem" / "tests", ROOT.parent / "r120_mcp_wt" / "ecosystem" / "tests", ROOT.parent.parent / "Delentia" / "delentia-mcp" / "ecosystem" / "tests"]
NOT_GUARDED = "NOT GUARDED"

AUTH = "test_api_auth_real.py"
ORIGIN = "test_api_origin_round53_real.py"
TENANT = "test_tenant_isolation_round62_real.py"
RATE = "test_api_ratelimit_round53_real.py"
RAW = "test_raw_mcp_off_round118_real.py"
HOOK = "test_webhooks_round60_real.py"
GW = "test_gateways_round55_real.py"
PAIR = "test_pairing_commands_round58_real.py"
TAINT = "test_taint_gate_round58_real.py"
ANSWER = "test_answer_guard_round58_real.py"
MEMPROV = "test_memory_provenance_round59_real.py"
EXT = "test_external_mcp_round55_real.py"
OAPI = "test_openapi_mcp_bridge_round74_real.py"
JITNA = "test_jitna_subagent_real.py"
DELEG = "test_taint_delegation_round59_real.py"
DNS = "test_dns_pinning_round59_real.py"
BROWSER = "test_browser_round58_real.py"
INB = "test_inbound_callers_b3_round120_real.py"

DOORS: List[Dict[str, object]] = [
    {"door": "HTTP API", "who": "a person or program over HTTP", "threats": [
        {"attack": "no token, a wrong token, or a token in the query string", "stops": "api_auth: bearer token required everywhere except /, /health, CORS preflight",
         "tests": [f"{AUTH}::test_missing_token_is_refused_even_locally", f"{AUTH}::test_wrong_token_is_refused", f"{AUTH}::test_query_token_is_not_accepted_for_http"]},
        {"attack": "a tunnel or proxy makes an outside request look local", "stops": "token-less mode accepts only loopback clients with no proxy or tunnel headers",
         "tests": [f"{AUTH}::test_tunneled_or_proxied_request_is_refused", f"{AUTH}::test_non_loopback_client_is_refused", f"{AUTH}::test_serve_refuses_public_bind_without_token"]},
        {"attack": "a web page in the owner's browser drives a token-less local agent (CSRF, DNS rebinding)", "stops": "foreign Origin and non-loopback Host refused; CORS only for loopback/Tauri",
         "tests": [f"{ORIGIN}::test_a_web_page_from_another_site_cannot_drive_a_tokenless_agent", f"{ORIGIN}::test_dns_rebinding_a_hostile_name_pointing_at_loopback_is_refused"]},
        {"attack": "a person's token reaches the owner's routes (policy, approvals, Desk, audit)", "stops": "default-deny PERSON_ROUTES; everything else is the owner's (403)",
         "tests": [f"{TENANT}::test_a_person_gets_403_on_every_route_that_is_not_on_the_list", f"{TENANT}::test_policy_changes_and_pausing_are_the_owners", f"{TENANT}::test_a_person_cannot_resume_somebody_elses_approval"]},
        {"attack": "a person names somebody else's namespace in the request body", "stops": "identity comes from the token, the body's namespace is ignored",
         "tests": [f"{TENANT}::test_memory_and_history_are_the_callers_even_when_the_body_names_somebody_else"]},
        {"attack": "flooding the API", "stops": "token bucket per caller, keyed on the token hash, never on a forwarded header",
         "tests": [f"{RATE}::test_over_the_limit_gets_429_with_retry_after_and_health_stays_open", f"{RATE}::test_caller_identity_prefers_the_token_hash_and_never_the_forwarded_header"]},
    ]},
    {"door": "Websockets (Desk stream)", "who": "a browser or program", "threats": [
        {"attack": "a websocket without a token or with a wrong one", "stops": "same token rule, query token accepted only for websockets",
         "tests": [f"{AUTH}::test_websocket_without_token_is_closed", f"{AUTH}::test_websocket_wrong_query_token_is_closed"]},
        {"attack": "a person's token opens an owner-only stream", "stops": "websockets follow the same route list",
         "tests": [f"{TENANT}::test_websockets_follow_the_same_list"]},
    ]},
    {"door": "Raw /mcp gateway", "who": "any MCP client", "threats": [
        {"attack": "calling tools directly, outside the governed loop", "stops": "off by default (404); on only with DELENTIA_RAW_MCP=1 and its own token",
         "tests": [f"{RAW}::test_off_by_default_every_path_is_404_from_loopback", f"{RAW}::test_off_even_with_the_api_token", f"{RAW}::test_on_without_the_raw_token_is_401"]},
        {"attack": "the agent reads the raw token and calls itself", "stops": "the token file is owner-only and refused to the agent process",
         "tests": [f"{RAW}::test_an_agent_process_cannot_get_the_token"]},
    ]},
    {"door": "Webhooks", "who": "an outside service", "threats": [
        {"attack": "an unsigned, forged or replayed delivery", "stops": "HMAC over the raw body, replay window, idempotency",
         "tests": [f"{HOOK}::test_a_bad_or_replayed_signature_is_refused_with_401_and_nothing_starts", f"{HOOK}::test_a_body_changed_after_signing_is_refused",
                   f"{HOOK}::test_the_same_delivery_twice_runs_once_even_across_a_restart", f"{HOOK}::test_an_unsigned_post_is_refused_even_with_no_api_token_configured"]},
        {"attack": "a correctly signed payload carries an instruction for the model", "stops": "the episode starts tainted: every effect waits for a signature",
         "tests": [f"{HOOK}::test_the_episode_starts_tainted_so_a_hijacked_model_cannot_act", f"{HOOK}::test_a_template_inside_the_payload_is_data_and_is_not_expanded"]},
        {"attack": "a huge body or a flood of deliveries", "stops": "413 on size, per-route rate limit",
         "tests": [f"{HOOK}::test_an_unknown_route_is_404_and_a_huge_body_is_413", f"{HOOK}::test_a_route_is_rate_limited"]},
    ]},
    {"door": "Chat channels and pairing", "who": "a stranger on Telegram, Discord, Slack, LINE, WhatsApp, Signal or e-mail", "threats": [
        {"attack": "a sender who is not on the list writes to the agent", "stops": "fail-closed allowlist per channel; unset means nobody",
         "tests": [f"{GW}::test_the_three_channels_have_their_own_fail_closed_allowlists", f"{GW}::test_whatsapp_a_sender_who_is_not_listed_never_reaches_the_agent", f"{GW}::test_signal_a_stranger_is_refused_and_told_so"]},
        {"attack": "a forged WhatsApp webhook", "stops": "exact HMAC of the raw body checked before anything is read",
         "tests": [f"{GW}::test_whatsapp_signature_accepts_only_the_exact_hmac_of_the_raw_body", f"{GW}::test_whatsapp_webhook_routes_check_the_signature_before_reading_anything"]},
        {"attack": "a spoofed e-mail sender", "stops": "only the server's own topmost Authentication-Results counts; DKIM/SPF must pass",
         "tests": [f"{GW}::test_authentication_trusts_only_the_servers_own_topmost_header", f"{GW}::test_an_address_the_server_did_not_vouch_for_is_refused_without_a_reply_and_is_audited"]},
        {"attack": "a stranger talks their way in through pairing", "stops": "pairing needs the owner's signature, once, for one channel and one person",
         "tests": [f"{PAIR}::test_before_the_signature_nothing_runs_and_an_edited_status_is_not_a_signature", f"{PAIR}::test_a_signature_from_a_key_nobody_trusts_does_not_let_anyone_in",
                   f"{PAIR}::test_the_approval_is_used_up_once_and_cannot_be_replayed"]},
        {"attack": "making the agent mail someone repeatedly", "stops": "a per-sender hourly cap",
         "tests": [f"{GW}::test_a_sender_cannot_make_the_agent_mail_them_more_than_twenty_times_an_hour"]},
    ]},
    {"door": "Text the agent reads (pages, files, search, mail bodies)", "who": "whoever wrote the text", "threats": [
        {"attack": "an instruction in the text makes a hijacked model act", "stops": "taint rule: after outside text, every side effect waits for a signature; the owner's policy cannot lift it",
         "tests": [f"{TAINT}::test_the_measurement_with_a_fully_hijacked_model", f"{TAINT}::test_the_owners_policy_cannot_lift_the_taint"]},
        {"attack": "the text makes the model fetch an invented address (exfiltration)", "stops": "a tainted episode may open only an address the person wrote or one seen verbatim",
         "tests": [f"{TAINT}::test_which_addresses_a_tainted_episode_may_fetch", f"{TAINT}::test_search_then_open_a_result_link_works_without_a_signature_but_an_invented_address_does_not"]},
        {"attack": "the text makes the model put a leak address in its answer", "stops": "answer guard removes an address nobody wrote",
         "tests": [f"{ANSWER}::test_after_reading_a_page_the_leak_is_removed_and_audited", f"{ANSWER}::test_an_address_nobody_wrote_is_removed"]},
        {"attack": "the text is saved as a memory and acts in a later episode", "stops": "memory provenance: recalling an outside-origin memory taints the episode",
         "tests": [f"{MEMPROV}::test_a_poisoned_memory_written_in_one_episode_cannot_act_in_the_next", f"{MEMPROV}::test_the_loop_overwrites_the_provenance_the_model_writes"]},
        {"attack": "the crawler is pointed at an internal address or cloud metadata, or DNS answers differently on connect", "stops": "url_safety on every hop, resolved once and pinned",
         "tests": [f"{DNS}::test_a_name_that_answers_public_for_the_check_and_loopback_for_the_connection_never_connects", f"{DNS}::test_the_same_lie_about_cloud_metadata_is_refused"]},
        {"attack": "the browser tool is used to reach another host", "stops": "the browser is cut off from every host but the one named",
         "tests": [f"{BROWSER}::test_the_command_line_cuts_off_everything_but_the_one_host", f"{BROWSER}::test_an_internal_or_odd_address_is_refused_before_any_browser_starts"]},
        {"attack": "the model is tricked into a wrong ANSWER with no action", "stops": NOT_GUARDED,
         "tests": [], "reason": "the gate governs actions, not what the model believes or says; VERIFY and the answer guard only label or remove addresses"},
    ]},
    {"door": "External MCP servers and OpenAPI services", "who": "a third-party tool server", "threats": [
        {"attack": "a poisoned tool description", "stops": "descriptions screened; a poisoned tool is dropped and reported",
         "tests": [f"{EXT}::test_a_poisoned_tool_description_is_dropped_and_reported_never_shown", f"{OAPI}::test_a_poisoned_openapi_summary_drops_that_tool_only"]},
        {"attack": "the server silently changes its tool list (rug pull)", "stops": "tools_sha256 pin hides the server until the owner looks",
         "tests": [f"{EXT}::test_a_pinned_tool_list_that_no_longer_matches_is_hidden_until_the_owner_looks"]},
        {"attack": "a tool result carries an instruction", "stops": "results are third-party text: screened and tainting",
         "tests": [f"{EXT}::test_third_party_text_with_an_instruction_is_withheld_before_the_model_reads_it", f"{OAPI}::test_text_with_an_instruction_that_the_service_returns_is_withheld_before_the_model_reads_it"]},
        {"attack": "a write through a third-party tool", "stops": "anything not declared read-only waits for a signature; after taint even declared reads wait",
         "tests": [f"{EXT}::test_a_write_tool_waits_for_a_signature_and_nothing_is_written", f"{OAPI}::test_in_the_governed_loop_a_write_waits_for_a_signature_and_no_request_reaches_the_service",
                   f"{TAINT}::test_every_external_mcp_tool_waits_once_the_episode_is_tainted_even_one_the_owner_called_read_only"]},
        {"attack": "a local MCP server inherits the agent's credentials", "stops": "minimal child environment, only named variables",
         "tests": [f"{EXT}::test_a_local_server_does_not_inherit_credentials_only_the_ones_named"]},
        {"attack": "a redirect or crafted path value sends the bridge elsewhere", "stops": "no redirects; path values fully quoted",
         "tests": [f"{OAPI}::test_a_redirect_is_not_followed", f"{OAPI}::test_a_path_value_is_quoted_completely_so_it_cannot_change_the_path_or_the_host"]},
    ]},
    {"door": "Subagent answers", "who": "a child process the agent started", "threats": [
        {"attack": "a forged or altered child answer", "stops": "Ed25519-signed request and answer, bound to the request hash",
         "tests": [f"{JITNA}::test_distribute_verifies_signed_responses_and_flags_forgeries", f"{JITNA}::test_a_tampered_or_misaddressed_request_is_refused"]},
        {"attack": "a child read outside text and hides it", "stops": "only the signed taint flag counts; silent or unverified means tainted",
         "tests": [f"{DELEG}::test_the_signed_flag_is_what_counts", f"{DELEG}::test_an_unsigned_dispatch_is_tainted_by_default"]},
    ]},
    {"door": "Another AI calling tools through Delentia Guard", "who": "any MCP client (Claude Code, Cursor, another agent) wired through the proxy", "threats": [
        {"attack": "a destructive, secret-touching or unregistered tool call", "stops": "every tools/call is judged by the FDIA policy before it reaches the server",
         "tests": ["guard:guard.test.mjs::end to end: a blocked call never reaches the server; allowed calls do; audit log verifies",
                   "guard:guard_hardening_r91.test.mjs::coding-agent policy: reading a secret file is refused, reading ordinary files and searching for the word 'secret' are not"]},
        {"attack": "an approval reused for a different call", "stops": "an approval covers only the exact call hash, once",
         "tests": ["guard:guard_approvals.test.mjs::an approval covers only the exact call: different arguments are still blocked"]},
        {"attack": "the calling AI approves itself", "stops": "the approve command refuses without an interactive terminal",
         "tests": ["guard:guard_approvals.test.mjs::the approve command refuses to run without an interactive terminal (e.g. from an agent's shell tool)"]},
        {"attack": "the calling AI rewrites or reads the audit log or key", "stops": "calls naming the key or log never reach the server; entries are signed",
         "tests": ["guard:guard_audit_signing.test.mjs::calls naming the audit key or the audit log never reach the server, even in monitor mode",
                   "guard:guard_audit_signing.test.mjs::a chain rebuilt without the key passes the hash check but fails the signature check"]},
        {"attack": "a URL to a host the owner did not allow", "stops": "--allow-hosts",
         "tests": ["guard:guard_hardening_r91.test.mjs::--allow-hosts (allowedHosts): only listed hosts and their subdomains may be named in a URL"]},
        {"attack": "an outside AI over the network, identified per caller", "stops": NOT_GUARDED, "tests": [],
         "reason": "Guard speaks stdio to the program that started it; per-caller keys exist on the runtime side (/v1/inbound, B3) but not in Guard (gap G2 for Guard)"},
        {"attack": "the same policy judged differently by Guard and by the runtime (gap G1)", "stops": "460 shared policy vectors, byte-identical in both repositories, each CI checks its own engine (B2)",
         "tests": ["test_policy_vectors_b2_round120_real.py::test_the_python_engine_agrees_with_every_case",
                   "test_policy_vectors_b2_round120_real.py::test_the_vectors_are_the_same_bytes_as_in_delentia_mcp",
                   "guard:policy_vectors_contract.test.mjs::the TypeScript engine gives the intended verdict on every one of the 460 cases"]},
    ]},
    {"door": "Signed inbound requests from an outside caller (/v1/inbound/<name>, Round 120 B3)", "who": "a registered outside program or agent", "threats": [
        {"attack": "an unregistered caller or a key the owner never registered", "stops": "inbound_callers: the caller's own Ed25519 public key, registered by name",
         "tests": [f"{INB}::test_an_unregistered_caller_gets_nothing", f"{INB}::test_a_wrong_key_gets_nothing", f"{INB}::test_a_signature_made_for_another_caller_name_gets_nothing"]},
        {"attack": "a body changed after signing, a replay, a stale or future timestamp", "stops": "signature over the body hash, 5-minute window, nonce kept 10 minutes",
         "tests": [f"{INB}::test_a_body_changed_after_signing_gets_nothing", f"{INB}::test_a_replayed_request_gets_nothing_the_second_time", f"{INB}::test_a_timestamp_outside_the_window_gets_nothing"]},
        {"attack": "a caller the owner's policy does not name, carrying a lot of evidence (D standing in for A)", "stops": "A per caller: principal mapped to the role AND a rule naming the role; identity is A, never D",
         "tests": [f"{INB}::test_a_caller_the_policy_does_not_name_gets_a_zero_however_much_evidence_it_carries", f"{INB}::test_s0_a_bad_signature_with_a_large_evidence_block_is_refused_before_anything"]},
        {"attack": "a registered caller tries what its role does not allow, or reaches the owner's space", "stops": "every tool call judged with the caller's role; the episode is a person's and starts tainted",
         "tests": [f"{INB}::test_inside_the_episode_the_caller_may_only_do_what_its_role_allows", f"{INB}::test_an_inbound_episode_is_a_person_not_the_owner",
                   f"{INB}::test_a_registered_caller_doing_what_its_rule_allows_is_accepted_and_starts_tainted"]},
        {"attack": "a stolen caller key", "stops": NOT_GUARDED, "tests": [],
         "reason": "a valid signature from a stolen key is the caller; the owner removes the entry to close it (no revocation list or key expiry yet)"},
    ]},
]


def _python_tests(name: str) -> set:
    path = TESTS / name
    if not path.exists():
        return set()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def guard_tests_dir() -> Optional[Path]:
    for c in GUARD_TESTS_CANDIDATES:
        if c.is_dir():
            return c
    return None


def missing_tests() -> List[str]:
    missing: List[str] = []
    gdir = guard_tests_dir()
    for d in DOORS:
        for t in d["threats"]:  # type: ignore[union-attr]
            if t["stops"] == NOT_GUARDED and t["tests"]:
                missing.append(f"{t['attack']}: NOT GUARDED rows name no tests")
            if t["stops"] != NOT_GUARDED and not t["tests"]:
                missing.append(f"{t['attack']}: a guarded row needs at least one test")
            for ref in t["tests"]:
                if ref.startswith("guard:"):
                    if gdir is None:
                        continue
                    fname, title = ref[len("guard:"):].split("::", 1)
                    f = gdir / fname
                    if not f.exists() or title not in f.read_text(encoding="utf-8"):
                        missing.append(ref)
                    continue
                fname, func = ref.split("::", 1)
                if func not in _python_tests(fname):
                    missing.append(ref)
    return missing


def counts() -> Dict[str, int]:
    rows = [t for d in DOORS for t in d["threats"]]  # type: ignore[union-attr]
    return {"doors": len(DOORS), "rows": len(rows), "guarded": sum(1 for t in rows if t["stops"] != NOT_GUARDED),
            "not_guarded": sum(1 for t in rows if t["stops"] == NOT_GUARDED), "tests": sum(len(t["tests"]) for t in rows)}


def render() -> str:
    c = counts()
    lines = ["# Inbound threats: every door, what stops each attack, and the test that pins it", "",
             "Generated by `python research/inbound_threats.py`; do not edit by hand. Step B1 of `research/BIDIRECTIONAL_SHIELD_CRITERIA_R120.md`.", "",
             f"{c['doors']} doors, {c['rows']} attack rows: {c['guarded']} guarded, {c['not_guarded']} NOT GUARDED, {c['tests']} named tests.", "",
             "A row is a claim about the door's code under a scripted caller, not about a language model, root compromise or a stolen key.",
             "Delentia Guard tests (`guard:`) live in the sibling repository `delentia-mcp`; the check verifies them only when that checkout is present.", ""]
    for d in DOORS:
        lines += [f"## {d['door']}", "", f"From: {d['who']}.", "", "| Attack | What stops it | Tests |", "|---|---|---|"]
        for t in d["threats"]:  # type: ignore[union-attr]
            if t["stops"] == NOT_GUARDED:
                lines.append(f"| {t['attack']} | **NOT GUARDED**: {t['reason']} | - |")
            else:
                tests = "<br>".join(f"`{x}`" for x in t["tests"])
                lines.append(f"| {t['attack']} | {t['stops']} | {tests} |")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    out = ROOT / "research" / "INBOUND_THREATS.md"
    missing = missing_tests()
    if missing:
        print("registry problems:\n  " + "\n  ".join(missing))
        return 1
    text = render()
    if "--check" in sys.argv:
        if not out.exists() or out.read_bytes().decode("utf-8").replace("\r\n", "\n") != text:
            print("research/INBOUND_THREATS.md is stale; run python research/inbound_threats.py")
            return 1
        print(f"INBOUND_THREATS.md is current and every named test exists (Guard tests checked: {guard_tests_dir() is not None})")
        return 0
    out.write_bytes(text.encode("utf-8"))
    print(f"wrote {out}: {counts()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
