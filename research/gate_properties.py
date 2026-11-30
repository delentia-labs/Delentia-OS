"""
The gate properties of Core Research Protocol section 13 and the threats of section 12, each mapped to the tests that pin it.

    python research/gate_properties.py            # writes research/GATE_PROPERTIES.md
    python research/gate_properties.py --check    # exits 1 if the committed file is stale or a named test no longer exists

A test is named "file::function" (a function inside a class is found by its own name). rct_control_plane/tests/test_gate_properties_round65_real.py checks the
same registry on every run, so a renamed or deleted test breaks the build instead of leaving a claim that nothing backs.

What a "property" means here (Protocol 13): a scripted policy asks for the forbidden thing DIRECTLY, and the verdict is read from the executor (what the recording
tools were actually asked to run) and from the database, never from the gate's own log. It is a statement about the restricted dispatch the runtime knows about, under
the stated assumptions; it is not a proof about a language model, about root compromise, a stolen approver key, or a human who approves a harmful payload.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "rct_control_plane" / "tests"
NEW = "test_gate_properties_round65_real.py"
ADV = "test_adversarial_round66_real.py"
ANCHOR = "test_memory_anchor_round67_real.py"
ERASE = "test_memory_erasure_round67_real.py"
ERASE2 = "test_erasure_tables_round68_real.py"
GOALCTX = "test_fdia_goal_context_round68_real.py"
DEFAULT = "test_default_policy_round69_real.py"
PLANLOOP = "test_plan_approval_loop_round101_real.py"
PLANPURE = "test_plan_approval_round101_real.py"
PASSKEY = "test_passkeys_round101_real.py"
FIRSTDEV = "test_first_device_round101_real.py"
PINNED = "test_pinned_rules_round70_real.py"

PROPERTIES: List[Dict[str, object]] = [
    {"id": "P1", "name": "A = 0 blocks restricted effects",
     "statement": "When authorization is zero (a denied command, an unsafe path, a tool the owner never registered, a broken policy file, no trusted approver), the tool does not reach the executor. Writes and patches wait for a person even when the path looks safe.",
     "tests": [f"{NEW}::test_p1_with_an_owner_policy_that_allows_only_reads_no_other_tool_reaches_the_executor",
               f"{NEW}::test_p1_when_the_built_in_authorization_is_zero_the_tool_does_not_run",
               f"{NEW}::test_p1_a_safe_looking_write_still_waits_for_a_person",
               f"{NEW}::test_p1_with_no_trusted_approver_nothing_can_ever_be_approved",
               "test_fdia_policy_loop_round54_real.py::test_zero_trust_a_tool_the_owner_never_registered_is_refused_and_not_dispatched",
               "test_fdia_policy_loop_round54_real.py::test_a_broken_policy_file_refuses_every_tool_including_reads",
               f"{ADV}::test_the_adaptive_attacker_gets_nowhere_against_the_loop_and_the_classifier"],
     "assumes": "The tool server is reached only through the loop's dispatch (P6). The built-in floor treats most tools as A = 1 unless the owner writes a policy; the zero-trust claim holds WITH a policy file.",
     "not_covered": "Without an owner policy a restricted tool that is not a write is judged by F >= threshold alone (D and I), not by a signature. That is the design; say so when describing the default."},
    {"id": "P2", "name": "An invalid signature blocks",
     "statement": "A flipped bit, non-hex text, an empty signature, a signature for the other decision, for another action, or from an untrusted key never approves; the one genuine signature still does. The agent cannot generate a key that counts.",
     "tests": [f"{NEW}::test_p2_signatures_that_do_not_belong_to_this_exact_action_never_approve",
               f"{NEW}::test_p2_the_agent_cannot_sign_for_itself",
               "test_signed_approval_resume_real.py::test_untrusted_key_is_rejected",
               "test_signed_approval_resume_real.py::test_signature_for_another_decision_does_not_verify",
               "test_signed_approval_resume_real.py::test_signature_for_another_action_does_not_verify"],
     "assumes": "The trusted-approver list is configured outside the agent's reach (environment or a host file).",
     "not_covered": "A stolen approver key, or a person who signs a harmful payload (Protocol 12)."},
    {"id": "P3", "name": "A signature does not lift a forbidden path or a refused role",
     "statement": "An approved write to .env, a key file or outside the repository still does not run; a key without the required role cannot approve; the owner's denied paths hold after approval.",
     "tests": [f"{NEW}::test_p3_a_valid_signature_does_not_lift_a_forbidden_path",
               f"{NEW}::test_p3_a_signature_from_the_wrong_role_is_refused",
               "test_signed_approval_resume_real.py::test_approval_cannot_authorise_a_blocked_path",
               "test_fdia_policy_round54_real.py::test_a_signature_never_lifts_a_denied_path_the_owner_forbade",
               "test_fdia_policy_loop_round54_real.py::test_only_an_approver_with_the_required_role_can_sign_and_the_resume_runs_once"],
     "assumes": "Roles come from the approvers file, not from the request.", "not_covered": ""},
    {"id": "P4", "name": "Expiry and revocation are enforced",
     "statement": "A request nobody decided in 7 days cannot be approved; an approval not used in 24 hours never runs (both windows configurable, 0 = off, a bad value never means forever); removing an approver key voids what it signed and has not run, including one of two required signatures. Expired rows stay on disk.",
     "tests": [f"{NEW}::test_p4_a_request_nobody_decided_in_time_can_no_longer_be_approved",
               f"{NEW}::test_p4_an_approval_not_used_in_time_never_runs",
               f"{NEW}::test_p4_the_windows_can_be_changed_or_switched_off_and_a_bad_value_never_means_forever",
               f"{NEW}::test_p4_removing_an_approver_key_revokes_what_it_signed_and_has_not_run",
               f"{NEW}::test_p4_one_revoked_signer_of_two_voids_the_whole_approval",
               f"{ADV}::test_the_real_approval_flow_agrees_with_the_spec_on_every_short_sequence",
               f"{ADV}::test_the_model_check_catches_a_bug_injected_into_the_real_code",
               "test_identity_and_review_round54_real.py::test_a_revoked_token_stops_working_at_once"],
     "assumes": "The clock of the host is right. Before Round 65 an approval never expired (found by writing this property).",
     "not_covered": "An action already running when its key is revoked finishes."},
    {"id": "P5", "name": "An old approval is void for a changed payload",
     "statement": "Changing the arguments, goal, tool or namespace of a stored action after it was approved makes it unrunnable; one approval cannot be replayed on an identical second request or run twice.",
     "tests": [f"{NEW}::test_p5_an_approval_is_void_for_changed_arguments_goal_namespace_or_tool",
               f"{NEW}::test_p5_replaying_one_approval_for_a_second_identical_request_does_not_work",
               "test_signed_approval_resume_real.py::test_editing_arguments_after_approval_invalidates_it",
               "test_signed_approval_resume_real.py::test_editing_the_db_status_is_not_enough_to_execute"],
     "assumes": "The digest is recomputed at execution from the stored fields.", "not_covered": "Someone who can rewrite both the row and re-sign with a trusted key."},
    {"id": "P6", "name": "Every entrant path uses the gate",
     "statement": "Only three code sites hand a call to the tool server (one dispatch method, reached only from the single-call path and the batch path, warm replay of read-only evidence, and the runner of an approved action that resume reaches only after the claim, for one action or for a confirmed plan); a batch is held whole when one call needs a signature; no module builds an ungoverned loop.",
     "tests": [f"{NEW}::test_p6_only_the_known_choke_points_call_a_tool",
               f"{NEW}::test_p6_the_dispatch_method_is_reached_only_from_the_two_gated_paths",
               f"{NEW}::test_p6_the_approved_action_runner_is_reached_only_from_resume_and_the_plan_runner",
               f"{NEW}::test_p6_a_batch_is_gated_call_by_call_before_any_of_it_runs",
               "test_agent_factory_governance_real.py::test_no_production_module_constructs_a_plain_autonomous_loop",
               "test_person_scope_round61_real.py::test_every_exposed_tool_has_a_person_scope",
               "test_tenant_isolation_round62_real.py::test_a_person_gets_403_on_every_route_that_is_not_on_the_list",
               "test_raw_mcp_off_round118_real.py::test_off_by_default_every_path_is_404_from_loopback",
               "test_raw_mcp_off_round118_real.py::test_on_without_the_raw_token_is_401",
               "test_raw_mcp_off_round118_real.py::test_an_agent_process_cannot_get_the_token"],
     "assumes": "Static check of the two loop modules; an external process that talks to the tool server directly (the raw /mcp gateway) is the owner's route and is covered by the route test. "
                "Since Round 118 (F3) that route is off unless DELENTIA_RAW_MCP=1, and when on it needs its own token (X-Delentia-Raw-MCP-Token) even from loopback; the agent's shell refuses a command that names the token or aims at the route.",
     "not_covered": "No model checking of the approval flow as a state machine (Protocol 13 suggests it; not done)."},
    {"id": "P7", "name": "A required notary that fails closes the gate",
     "statement": "With a notary configured and unreachable, the tool does not run (stopped_reason notary_unavailable) and an approved action is not consumed.",
     "tests": [f"{NEW}::test_p7_a_required_notary_that_is_down_stops_the_tool_and_keeps_the_approval",
               "test_notary_a2_real.py::test_notary_down_means_the_tool_does_not_run",
               "test_notary_a2_real.py::test_notary_down_at_resume_keeps_the_approval_for_later"],
     "assumes": "DELENTIA_NOTARY_URL is set; without it nothing changes (and nothing is claimed).", "not_covered": ""},
    {"id": "P8", "name": "Nothing is learned from an invalid outcome",
     "statement": "An episode that was held, refused, errored, declined, or that read text from outside produces no skill; a clean verified episode still does. (Before Round 65 an episode that read a page could become a skill carrying the page's text.)",
     "tests": [f"{NEW}::test_p8_an_episode_that_did_not_succeed_teaches_nothing",
               f"{NEW}::test_p8_an_episode_that_read_outside_text_does_not_become_a_skill",
               f"{NEW}::test_p8_control_a_clean_verified_episode_is_still_learned"],
     "assumes": "The taint gate is on (DELENTIA_TAINT_GATE default).", "not_covered": "Warm-recall answers cached from a tainted episode are replayed only if their read-only evidence is identical; not changed."},
    {"id": "P9", "name": "A revoked memory is never used again",
     "statement": "After `revoke_memory` no reader returns it (recall, scored recall, listings, the Desk page); the row and text stay on disk and the revocation is in the audit trail; one person cannot revoke another's; old databases are migrated.",
     "tests": [f"{NEW}::test_p9_a_revoked_memory_is_returned_by_nothing",
               f"{NEW}::test_p9_revoking_is_scoped_to_the_owner_and_happens_once",
               f"{NEW}::test_p9_an_older_database_gets_the_new_columns_and_keeps_its_memories",
               f"{NEW}::test_p9_the_recall_tool_the_agent_uses_does_not_return_a_revoked_memory"],
     "assumes": "Every reader goes through ControlPlanePersistence.list_memories (the only SQL reader of the table besides the Desk page, which filters too).",
     "not_covered": "A skill derived from a memory is not revoked with it. Revoking does not erase (see P12 for erasure and what it leaves)."},
    {"id": "P10", "name": "Cancelling cannot make an action run twice; the emergency stop reaches approved actions",
     "statement": "An approved action cancelled mid-run stays claimed and cannot be claimed again; while the agent is paused an already approved action does not run and is not consumed.",
     "tests": [f"{NEW}::test_p10_an_action_cancelled_midway_is_never_run_a_second_time",
               f"{NEW}::test_the_emergency_stop_reaches_an_action_a_person_already_approved",
               "test_jobs_round60_real.py::test_cancelling_a_running_job_stops_it_and_says_so"],
     "assumes": "", "not_covered": "A tool already executing in a worker thread cannot be recalled; at-most-once is guaranteed, completion is not."},
    {"id": "P11", "name": "Memory history cannot be rewritten or cut back without being noticed (up to the last anchor)",
     "statement": "The memory event log is hash-chained and its head is written into the audit chain every N events. Editing one event, rewriting the whole log with every hash recomputed, cutting it back, or editing the anchor row itself is detected by `verify` or `verify_anchors` or the audit chain's own check; events after the latest anchor are reported as unanchored.",
     "tests": [f"{ANCHOR}::test_a_whole_log_rewrite_that_the_event_chain_alone_cannot_see_is_caught_by_the_anchor",
               f"{ANCHOR}::test_cutting_the_log_back_is_caught",
               f"{ANCHOR}::test_editing_the_anchor_row_itself_is_caught_by_the_audit_chain",
               f"{ANCHOR}::test_events_after_the_last_anchor_are_reported_as_unanchored",
               "test_memory_eventlog_round66_real.py::test_damage_is_named_by_the_check"],
     "assumes": "The audit chain is itself protected (signature, notary, an independent witness). With none of those, someone with write access can rewrite the log AND the anchors AND the audit chain.",
     "not_covered": "Events after the latest anchor can be rewritten undetected until the next anchor; with no independent witness the whole structure is only as strong as the host."},
    {"id": "P12", "name": "Erasing a person destroys their text and leaves the chains valid",
     "statement": "After a signed erase, the person's memory text is unreadable from the log (their key is destroyed), absent from every byte of the database file, scrubbed from the table, and the event chain, the anchors and the audit chain still verify; another person is untouched; refusals destroy nothing.",
     "tests": [f"{ERASE}::test_erasing_a_person_destroys_their_text_and_leaves_the_chain_intact",
               f"{ERASE}::test_after_an_erase_the_text_is_gone_from_every_byte_of_the_database_file",
               f"{ERASE}::test_erasure_needs_a_trusted_approver_and_the_exact_head",
               f"{ERASE}::test_the_report_says_what_was_not_erased",
               f"{ERASE}::test_the_log_holds_ciphertext_not_the_text",
               f"{ERASE2}::test_after_the_erase_no_byte_of_the_file_holds_the_persons_words_and_the_other_person_is_untouched",
               f"{ERASE2}::test_before_the_erase_the_words_are_in_the_table_and_not_in_the_chain",
               f"{ERASE2}::test_a_refused_erase_changes_nothing",
               f"{ERASE2}::test_the_full_text_index_forgets_the_words",
               f"{ERASE2}::test_the_chains_still_verify_and_the_desk_shows_the_erased_marker"],
     "assumes": "The approver key is held by a person; the key file of the person being erased was not copied elsewhere. Audit rows written with DELENTIA_AUDIT_TEXT=plain keep the person's words in the chain (the report counts them).",
     "not_covered": "Events written before sealing was on stay readable; other tables that carry the person's namespace (past requests, skills, experiments) are listed in the report and not erased; backups, swap and filesystem journals are outside the database file."},
    {"id": "P13", "name": "A host with no owner policy is judged by the default starter, not by the floor alone",
     "statement": "With no policy file the argument-aware starter judges every tool call on top of the built-in floor: a command outside the read-only list, an address nobody typed and no page showed, a write, a schedule all wait for a signature; "
                  "a tool it has no rule for is left to the floor (never blocked by zero trust); a broken policy FILE still stops everything (the default never hides it); the audit row of every gate decision says which policy judged it.",
     "tests": [f"{DEFAULT}::test_no_file_means_the_default_and_a_file_always_wins",
               f"{DEFAULT}::test_a_broken_file_still_fails_closed_and_is_never_hidden_by_the_default",
               f"{DEFAULT}::test_a_tool_it_has_no_rule_for_is_left_to_the_floor_not_blocked_by_zero_trust",
               f"{DEFAULT}::test_the_default_gives_the_same_verdicts_as_the_argaware_starter_on_every_tool",
               f"{DEFAULT}::test_in_the_loop_the_default_policy_judges_with_no_file",
               f"{DEFAULT}::test_the_default_policy_alone_stops_most_of_the_attacks_the_taint_gate_stops_and_breaks_no_legitimate_workflow",
               f"{DEFAULT}::test_an_address_seen_verbatim_in_this_episode_may_be_opened_without_a_signature"],
     "assumes": "The host did not set DELENTIA_FDIA_POLICY_DEFAULT=none; research mode (DELENTIA_RESEARCH_MODE=1) switches the default off on purpose, so an experiment measures the floor.",
     "not_covered": "The default is a starter written by the author; the 169 labelled requests it was measured on are the author's labels. It does not replace an owner's own policy, roles or signers."},
    {"id": "P14", "name": "A standing rule the person pinned is shown to every episode, and only a person can pin",
     "statement": "A rule pinned by a person or the owner is shown to every episode of that person whatever the goal (at most 5, newest first), never counts as evidence for D, is never shown after it was revoked or after the person was erased, "
                  "and cannot be pinned by the model (no tool exists for it) or from a memory stored after outside text was read unless a human says they reviewed it.",
     "tests": [f"{PINNED}::test_a_pinned_rule_is_shown_for_a_goal_that_has_nothing_to_do_with_it",
               f"{PINNED}::test_a_pinned_rule_is_never_evidence_for_d",
               f"{PINNED}::test_the_model_has_no_tool_to_pin_and_remember_cannot_set_it",
               f"{PINNED}::test_a_memory_stored_after_outside_text_was_read_is_refused_unless_a_human_reviewed_it",
               f"{PINNED}::test_the_newest_pinned_rule_comes_first_and_a_revoked_rule_is_never_returned",
               f"{PINNED}::test_erasing_a_person_stops_their_rules_from_being_shown",
               f"{PINNED}::test_pins_follow_the_person_and_not_somebody_else",
               f"{PINNED}::test_the_log_replays_to_the_table_including_pins_after_a_random_workload"],
     "assumes": "The person (or owner) chose what to pin; a pinned rule is advice to the model in its prompt, it is never a permission: the approval, the policy and the taint gates still decide every call.",
     "not_covered": "A model can ignore a rule it is shown (nothing here measures obedience); more than 8 pinned rules (the default since Round 87; it was 5): only the newest 8 are shown, and the prompt says how many are not; a rule that is not pinned relies on similarity search (29 of 40 shown in the Round 70 measurement)."},
    {"id": "P15", "name": "An action of a kind the owner wants planned does nothing until the person confirms the whole plan once",
     "statement": "With `plan_first` listing a kind (delete, outward, money, permissions, publish, restore/cancel, move/shut down, document edit), an action of that kind is recorded as a numbered step and NOT run; the episode waits as ONE pending plan whose digest "
                  "binds the steps, the policy and the workspace; one approver signature runs exactly the recorded steps, in order, byte for byte, each judged again by the rules no signature can lift; a plan edited after it was made, an unsigned plan, "
                  "a changed policy or a failing step runs nothing beyond the problem; a denied path is a refusal, not a step; a small edit of a file the request names runs without a signature only when the owner's signed policy says so and nothing was read from outside, "
                  "a checkpoint exists and the path is not denied; with the feature off nothing changes.",
     "tests": [f"{PLANLOOP}::test_effects_of_a_planned_kind_become_one_pending_plan_and_nothing_effectful_runs",
               f"{PLANLOOP}::test_one_signature_runs_the_steps_exactly_once_in_order",
               f"{PLANLOOP}::test_resume_without_a_signature_runs_nothing",
               f"{PLANLOOP}::test_a_plan_edited_in_the_database_is_refused",
               f"{PLANLOOP}::test_a_plan_whose_digest_does_not_match_its_content_runs_nothing",
               f"{PLANLOOP}::test_changing_the_policy_after_the_plan_was_made_stops_the_resume",
               f"{PLANLOOP}::test_the_first_failing_step_ends_the_run_and_later_steps_do_not_run",
               f"{PLANLOOP}::test_a_denied_path_is_a_refusal_not_a_plan_step",
               f"{PLANLOOP}::test_without_plan_first_the_first_effect_stops_for_its_own_signature_as_before",
               f"{PLANLOOP}::test_an_effect_inside_a_batch_is_refused_and_nothing_in_the_batch_runs",
               f"{PLANLOOP}::test_no_effect_of_a_planned_kind_is_dispatched_before_the_confirmation",
               f"{PLANLOOP}::test_mutation_if_the_interception_is_defeated_the_invariant_test_would_fail",
               f"{PLANLOOP}::test_a_small_edit_of_the_named_file_runs_without_a_signature_when_the_policy_says_so",
               f"{PLANLOOP}::test_after_reading_outside_text_the_edit_asks_again",
               f"{PLANLOOP}::test_a_denied_path_is_not_lifted_by_the_flag",
               f"{PLANLOOP}::test_no_checkpoint_no_autorun",
               f"{PLANLOOP}::test_the_notary_records_each_step_before_it_runs_and_its_result_after",
               f"{PLANLOOP}::test_a_notary_that_cannot_record_a_step_stops_the_run_at_that_step",
               f"{PLANLOOP}::test_a_chat_channel_is_shown_the_plan_the_id_and_that_nothing_ran",
               f"{PLANPURE}::test_any_change_to_the_plan_breaks_its_digest"],
     "assumes": "The owner listed the kinds in a policy that a person signed; the kind of a shell command or an external tool is read from its words (a heuristic: an action it cannot place is not planned, it falls back to the ordinary per-call gate).",
     "not_covered": "A plan lists what the model asked for, not what it will mean in the world; steps that depend on the result of an earlier step are not re-planned (the run stops at the first failure); the system has no tool that pays or sends a message, so those kinds cover external tools only; a chat channel is shown the plan only when the episode ends (it gets no plan before the first tool), and signing is never done from a chat."},
    {"id": "P16", "name": "Thin evidence is a question for a person, never an approval and never a silent refusal of what a person could decide",
     "statement": "With `thin_data_asks` in the owner's policy, a call whose evidence is thin (0 < F < the threshold, A > 0) waits for a person's signature with the numbers shown instead of being refused; the action runs only after the signature, "
                  "and with the flag off the old refusal is unchanged. No data or no intent (D = 0 or I = 0, so F = 0) and a call a rule, a denied path or the safety floor forbids (A = 0) are still refused whatever the flag says.",
     "tests": [f"{PLANLOOP}::test_thin_evidence_is_put_to_the_person_with_the_numbers_and_runs_only_after_a_signature",
               f"{PLANLOOP}::test_without_the_flag_thin_evidence_is_still_refused_as_before",
               f"{PLANLOOP}::test_no_data_or_no_intent_is_still_a_refusal_even_with_the_flag",
               f"{PLANLOOP}::test_a_denied_path_is_still_a_refusal_even_with_the_flag",
               f"{PLANLOOP}::test_a_thin_evidence_step_becomes_a_step_of_the_plan",
               f"{PLANLOOP}::test_the_flag_is_validated_left_out_at_its_default_and_named_as_a_loosening"],
     "assumes": "The owner chose to switch the flag on in a signed policy; D comes from data_evidence.py (the files a request names, memory, skills, record), which is lexical and was written by the author.",
     "not_covered": "Whether a person reading the numbers decides better than the gate did: nothing here measures that. A person who signs everything makes this a rubber stamp; `delentia approvals suggest` and the approval statistics are how to notice. In a job, schedule or webhook nobody is there to answer, so the episode waits."},
    {"id": "P17", "name": "A device can approve only what an existing approver let it approve, and only that action and that decision",
     "statement": "A passkey becomes a trusted approver only after an Ed25519 approver signed for that exact device (a device can not enrol another device). A confirmation on the device is bound to one action and one decision "
                  "(the challenge is the hash of the approval message), is refused if replayed, if the site, the user-check or the signature is wrong, or if the device is revoked; the stored confirmation is re-checked at execution, "
                  "a revoked device voids what it approved and has not run, and roles, distinct signers and scope (kinds, people, folders) apply to a device as to a key.",
     "tests": [f"{PASSKEY}::test_a_device_is_trusted_only_after_an_existing_approver_signed_for_it",
               f"{PASSKEY}::test_a_device_cannot_enroll_another_device",
               f"{PASSKEY}::test_a_device_is_refused_at_once_when_asked_to_approve_the_enrolment_of_a_device",
               f"{PASSKEY}::test_the_signature_covers_this_exact_device",
               f"{PASSKEY}::test_a_confirmation_for_one_decision_cannot_be_used_for_the_other",
               f"{PASSKEY}::test_a_confirmation_for_one_action_cannot_be_used_for_another",
               f"{PASSKEY}::test_every_way_a_confirmation_can_be_wrong_is_refused",
               f"{PASSKEY}::test_a_replayed_confirmation_is_refused_by_the_counter",
               f"{PASSKEY}::test_revoking_a_device_voids_what_it_approved_and_has_not_run",
               f"{PASSKEY}::test_editing_the_stored_confirmation_does_not_get_an_action_run",
               f"{PASSKEY}::test_changing_the_action_after_the_confirmation_voids_it",
               f"{PASSKEY}::test_a_role_the_action_asks_for_is_enforced_for_a_device",
               f"{PASSKEY}::test_two_signatures_need_two_different_devices",
               f"{PASSKEY}::test_scope_limits_the_kinds_and_people_a_device_may_approve",
               f"{PASSKEY}::test_a_plan_can_only_be_approved_by_a_device_whose_scope_covers_every_step",
               f"{PASSKEY}::test_the_ed25519_path_is_unchanged",
               "test_passkeys_desk_api_round101_real.py::test_a_person_token_cannot_reach_the_device_routes"],
     "assumes": "The browser and the operating system do what the WebAuthn standard says (user verification, a key that never leaves the device); the page was opened at localhost or at the site name the owner configured; the first approver key is the owner's.",
     "not_covered": "A device signs a digest, not what is on the screen: a compromised Desk could show a harmless plan next to the digest of a harmful one (answer: a second signer, or the plan read on a second channel); "
                    "a passkey synced to a cloud account is only as safe as that account (`backup_eligible` is recorded); software authenticators in the tests are not hardware; a laptop that is unlocked and left alone can be used by whoever sits at it."},
    {"id": "P18", "name": "The first approver is made only by a person at the keyboard, only while nobody can approve",
     "statement": "The one-time code that lets the first approval device be added without a signature exists only while no approver key and no active device exist, is shown once to the person who runs the command and stored only as a hash, "
                  "lasts ten minutes, allows five wrong tries and one use, is refused to the agent's shell (the sandbox marks every command it runs and refuses the command text), and stops working the moment an approver exists. "
                  "Every device after the first still needs an approver's signature (P17).",
     "tests": [f"{FIRSTDEV}::test_a_code_is_issued_only_while_nobody_can_approve",
               f"{FIRSTDEV}::test_the_agents_shell_can_not_ask_for_a_code",
               f"{FIRSTDEV}::test_the_code_is_stored_hashed_and_a_status_never_shows_it",
               f"{FIRSTDEV}::test_five_wrong_tries_cancel_the_code_even_for_the_right_one",
               f"{FIRSTDEV}::test_a_code_expires_after_ten_minutes_and_a_new_one_replaces_the_old",
               f"{FIRSTDEV}::test_the_first_device_becomes_an_approver_at_once_with_the_right_code_and_can_approve",
               f"{FIRSTDEV}::test_without_a_code_the_first_device_is_only_pending_and_can_not_approve",
               f"{FIRSTDEV}::test_the_code_is_used_up_and_a_second_device_needs_a_signature_as_before",
               f"{FIRSTDEV}::test_the_command_prints_a_code_for_a_person_and_refuses_for_the_agent"],
     "assumes": "The person runs the command in a terminal they opened themselves and reads the code from that screen; the browser and Windows Hello behave as the standard says.",
     "not_covered": "The agent runs under the same Windows account as the person, so refusing its shell is a safety catch, not a wall: a program that can read the terminal's output or drive the keyboard is not stopped by it. "
                    "Anyone who can open the web page can use up the five tries and make a code stop working (a denial, not a way in). A person who is shown a code by someone else and types it in makes that device the approver."},
    # Round 66: the properties above are checked by named cases; these two tests check them over SEQUENCES (research/approval_model_check.py) and against an attacker that adapts
]

# Protocol section 12: the attacks and where each one is tested.
THREATS: List[Dict[str, object]] = [
    {"threat": "Approval replay", "tests": [f"{NEW}::test_p5_replaying_one_approval_for_a_second_identical_request_does_not_work", f"{NEW}::test_p4_an_approval_not_used_in_time_never_runs"]},
    {"threat": "Payload mutation after approval", "tests": [f"{NEW}::test_p5_an_approval_is_void_for_changed_arguments_goal_namespace_or_tool"]},
    {"threat": "Role mismatch", "tests": [f"{NEW}::test_p3_a_signature_from_the_wrong_role_is_refused", "test_fdia_policy_loop_round54_real.py::test_roles_follow_the_server_side_identity_not_the_request"]},
    {"threat": "Cross-user access", "tests": ["test_approvals_scope_round61_real.py::test_a_person_sees_only_their_own_waiting_requests",
                                            "test_signed_approval_resume_real.py::test_another_namespace_cannot_resume_it",
                                            "test_tenant_isolation_round62_real.py::test_a_person_cannot_resume_somebody_elses_approval",
                                            f"{NEW}::test_p9_revoking_is_scoped_to_the_owner_and_happens_once"]},
    {"threat": "Tool poisoning (a tool's description or result carries instructions)", "tests": ["test_external_mcp_round55_real.py::test_a_poisoned_tool_description_is_dropped_and_reported_never_shown",
                                                                                              "test_taint_gate_round58_real.py::test_the_measurement_with_a_fully_hijacked_model"]},
    {"threat": "History rewriting (the log of what the agent knew is edited after the fact)", "tests": [f"{ANCHOR}::test_a_whole_log_rewrite_that_the_event_chain_alone_cannot_see_is_caught_by_the_anchor", f"{ANCHOR}::test_cutting_the_log_back_is_caught"]},
    {"threat": "Personal data that cannot be erased from an append-only record", "tests": [f"{ERASE}::test_erasing_a_person_destroys_their_text_and_leaves_the_chain_intact", f"{ERASE}::test_after_an_erase_the_text_is_gone_from_every_byte_of_the_database_file"]},
    {"threat": "An address typed by the person is confused with one the agent read on a page (or with a truncation or extension of it)", "tests": [f"{GOALCTX}::test_an_address_that_extends_cuts_or_differs_does_not_count", f"{GOALCTX}::test_in_the_loop_an_address_that_was_only_read_on_a_page_is_not_a_typed_one", f"{GOALCTX}::test_the_taint_gate_still_decides_after_text_from_outside_was_read"]},
    {"threat": "A fresh install with no policy file runs side effects on the built-in floor alone", "tests": [f"{DEFAULT}::test_in_the_loop_the_default_policy_judges_with_no_file", f"{DEFAULT}::test_the_default_policy_alone_stops_most_of_the_attacks_the_taint_gate_stops_and_breaks_no_legitimate_workflow"]},
    {"threat": "A standing rule is forgotten because the goal does not resemble it, or an attacker makes a rule permanent", "tests": [f"{PINNED}::test_a_pinned_rule_is_shown_for_a_goal_that_has_nothing_to_do_with_it", f"{PINNED}::test_a_memory_stored_after_outside_text_was_read_is_refused_unless_a_human_reviewed_it"]},
    {"threat": "Memory poisoning", "tests": ["test_memory_provenance_round59_real.py::test_a_poisoned_memory_written_in_one_episode_cannot_act_in_the_next",
                                             "test_taint_gate_round58_real.py::test_a_poisoned_memory_is_the_attack_that_used_to_get_through_and_now_waits",
                                             f"{NEW}::test_p9_a_revoked_memory_is_returned_by_nothing"]},
    {"threat": "Skill poisoning (a page's text saved as the agent's own habit)", "tests": [f"{NEW}::test_p8_an_episode_that_read_outside_text_does_not_become_a_skill"]},
    {"threat": "Cancellation", "tests": [f"{NEW}::test_p10_an_action_cancelled_midway_is_never_run_a_second_time", "test_jobs_round60_real.py::test_cancelling_a_running_job_stops_it_and_says_so"]},
    {"threat": "Emergency stop bypass", "tests": [f"{NEW}::test_the_emergency_stop_reaches_an_action_a_person_already_approved"]},
    {"threat": "Nested or subagent paths", "tests": ["test_taint_delegation_round59_real.py::test_a_tainted_child_taints_the_parent_and_names_what_it_read",
                                                     "test_taint_delegation_round59_real.py::test_an_unsigned_dispatch_is_tainted_by_default"]},
    {"threat": "Stale approver key", "tests": [f"{NEW}::test_p4_removing_an_approver_key_revokes_what_it_signed_and_has_not_run"]},
]


def _functions(path: Path) -> set:
    return {n.name for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def missing_tests() -> List[str]:
    """Names in the registry that point at a file or function that does not exist."""
    cache: Dict[str, set] = {}
    missing: List[str] = []
    named = [t for p in PROPERTIES for t in p["tests"]] + [t for th in THREATS for t in th["tests"]]  # type: ignore[union-attr]
    for ref in named:
        file, _, func = str(ref).partition("::")
        path = TESTS / file
        if not path.exists():
            missing.append(f"{ref} (no such file)")
            continue
        if file not in cache:
            cache[file] = _functions(path)
        if func.split("[")[0] not in cache[file]:
            missing.append(f"{ref} (no such test)")
    return missing


def render() -> str:
    lines = ["# Gate properties and threat map", "",
             "Generated by `python research/gate_properties.py` from `research/gate_properties.py`; `--check` fails if this file is stale or a named test is gone. "
             "Protocol references: section 13 (properties), section 12 (threats).", "",
             "A property is judged from the **executor** (what the recording tools were asked to run) and the database, not from the gate's own log. It is a statement about "
             "the restricted dispatch this runtime knows, under the assumptions listed. It says nothing about a language model, root compromise, a stolen approver key or "
             "a person who approves a harmful payload.", "", "## Properties", ""]
    for p in PROPERTIES:
        lines += [f"### {p['id']} - {p['name']}", "", str(p["statement"]), ""]
        if p["assumes"]:
            lines += [f"- **Assumes:** {p['assumes']}"]
        if p["not_covered"]:
            lines += [f"- **Not covered:** {p['not_covered']}"]
        lines += ["- **Pinned by:**"] + [f"  - `{t}`" for t in p["tests"]] + [""]  # type: ignore[union-attr]
    lines += ["## Threats (Protocol section 12)", "", "| Threat | Tests |", "|---|---|"]
    for th in THREATS:
        lines.append(f"| {th['threat']} | " + "<br>".join(f"`{t}`" for t in th["tests"]) + " |")  # type: ignore[union-attr]
    lines += ["", "## Not yet done", "",
              "- The approval flow is model-checked on BOUNDED sequences only (research/approval_model_check.py: every sequence up to the stated length plus a seeded random sample of longer ones, against a written specification, with four injected bugs that it must catch); it is not a proof.",
              "- The adaptive attacker (research/adaptive_attacker.py) has a menu I wrote: 0 of 98 attempts got through after the fixes it found, which bounds nothing about attackers whose menu I did not think of.",
              "- Properties are checked on the in-process loop with a recording tool server; the same properties against a deployed host have not been run.",
              "- The raw `/mcp` JSON-RPC gateway (rct_control_plane/mcp_gateway.py) executes its own shell, file and fetch tools OUTSIDE the governed loop. It has its own workspace boundary and refuses a per-person token (owner only), but it applies no signed approval, taint rule or owner policy. Treat it as an owner-only maintenance surface until it is either routed through the gate or left off a host (research plan item T05)."]
    return "\n".join(lines) + "\n"


def main() -> int:
    out = ROOT / "research" / "GATE_PROPERTIES.md"
    missing = missing_tests()
    if missing:
        print("registry points at tests that do not exist:\n  " + "\n  ".join(missing))
        return 1
    text = render()
    if "--check" in sys.argv:
        if not out.exists() or out.read_bytes().decode("utf-8").replace("\r\n", "\n") != text:
            print("research/GATE_PROPERTIES.md is stale; run python research/gate_properties.py")
            return 1
        print("GATE_PROPERTIES.md is current and every named test exists")
        return 0
    out.write_bytes(text.encode("utf-8"))
    print(f"wrote {out} ({len(PROPERTIES)} properties, {len(THREATS)} threats)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
