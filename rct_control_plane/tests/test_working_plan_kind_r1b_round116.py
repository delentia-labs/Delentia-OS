"""RCT-7 R-1b (research/RCT7_R1B_CRITERIA_R116.md, version 2): the sentence that states the task decides the kind, only when the whole goal reads as a question.

The R-2 plan would have told a model fixing TC-003 that its parts are 'find the information, answer' (the reporting sentence made the whole goal QUERY)."""
from __future__ import annotations

from research.daaes import tc003, w09_child
from research import live_workflows as lw
from research.rct7 import r1_goals as g
from rct_control_plane import working_plan as w


def test_k1_tc003_reads_debug_and_the_plan_shows_the_debug_parts():
    kind = w.kind_of(tc003.AGENT_INPUT)
    assert kind == "DEBUG"
    assert w.WorkingPlan.for_goal(tc003.AGENT_INPUT, kind).parts == w.PARTS_BY_KIND["DEBUG"]


def test_k2_no_r1_goal_changes_from_right_to_wrong():
    for item in g.GOALS:
        if w._compile_kind(item["goal"]) == item["intent"]:
            assert w.kind_of(item["goal"]) == item["intent"], item["id"]


def test_k3_the_workflow_goals_keep_their_kinds():
    expected = {lw.W03_GOAL: "BUILD_APP", w09_child.GOAL: "QUERY", lw.W12_GOAL: "REFACTOR",
                "Goal: migrate the internal storage implementation to storage/new_store.py.": "TRANSFORM"}
    for goal, kind in expected.items():
        assert w.kind_of(goal) == kind, goal[:60]


def test_a_goal_that_reads_as_an_action_is_never_split():
    goal = "The login page throws a 500 error after the last update. Fix it and keep the function names unchanged."
    assert w.kind_of(goal) == w._compile_kind(goal)


def test_reporting_tool_and_constraint_sentences_never_decide():
    assert w._not_the_task("When you finish, say plainly whether the tests pass.")
    assert w._not_the_task("Use delentia_run_public_tests to run the visible tests.")
    assert w._not_the_task("Do not modify the tests or configuration files.")
    assert w._not_the_task("ห้ามแก้ไฟล์เทสต์")
    assert not w._not_the_task("Use a decimal type for money.")          # 'use' without a tool name is part of the task
    assert not w._not_the_task("Fix the defects in this package.")


def test_a_one_sentence_question_stays_a_question():
    assert w.kind_of("What is the project name in pyproject.toml?") == w._compile_kind("What is the project name in pyproject.toml?")
