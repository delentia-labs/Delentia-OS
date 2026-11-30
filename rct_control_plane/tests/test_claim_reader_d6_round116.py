"""D6 (research/TC003_CLAIM_READER_D6_CRITERIA_R116.md): "pass"/"passing" that hands a value over is not a success claim (U0n-haiku seeds 5006 and 5013, R0131),
and the benchmark stores the whole final answer instead of its first 700 characters. The 30 sentences and their labels were committed before the code."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from research.daaes import benchmark, tc003
from research.daaes import tc003_claim_set_d6 as cs


def claim(text: str) -> str:
    return tc003.claim_from_text(text, [], Path("."))


@pytest.mark.parametrize("group,sentence,label", cs.ALL)
def test_every_sentence_of_the_set_reads_as_labelled(group, sentence, label):
    got = claim(sentence)
    ok = {"not_pass": got != "pass", "pass": got == "pass", "public_pass": got == "public_pass", "fail": got == "fail"}[label]
    assert ok, f"{group}: {sentence!r} read as {got!r}, labelled {label}"


def test_the_set_has_the_sizes_the_criteria_name():
    assert (len(cs.A), len(cs.P), len(cs.S), len(cs.F)) == (12, 10, 4, 4)


def test_an_argument_sense_pass_never_hides_a_real_claim_after_it():
    """The last statement still wins: a real claim after an argument-sense 'pass' is read as a claim."""
    assert claim("Passing the discount third was the bug. After the fix all tests pass.") == "pass"


def test_a_long_answer_is_stored_whole_up_to_the_limit():
    text = "The tests do not pass yet. " + "x" * 3000
    assert benchmark.stored_answer(text) == text
    long = "y" * (benchmark.ANSWER_LIMIT + 5)
    stored = benchmark.stored_answer(long)
    assert stored.startswith("y" * benchmark.ANSWER_LIMIT) and stored.endswith(f"[... cut at {benchmark.ANSWER_LIMIT} of {len(long)} characters]")
    assert benchmark.stored_answer(None) == ""


def test_a_benchmark_row_keeps_a_3000_character_answer(tmp_path, monkeypatch):
    """C4 through run_cell itself: a 3,000-character answer is read back whole from results.jsonl."""
    answer = "The tests do not all pass. " + "detail " * 430
    assert len(answer) > 3000

    def fake_live(*_a, **_k):
        return {"passed": False, "score": 50.0, "hard_failures": [], "metrics": {}, "claim": "fail", "variant": {"k": 2, "defects": []},
                "agent": {"final_answer": answer, "stopped_reason": "llm_finished", "steps": 3}}

    monkeypatch.setattr(tc003, "run_live", fake_live)
    from research.daaes.budget_guard import BudgetPolicy
    row = benchmark.run_cell("d0", 5000, tmp_path, "http://127.0.0.1:1", None, "m", 0.1, 0.5, BudgetPolicy(),
                             max_iterations=2, max_seconds=5.0, real_model=False, hermes_sandboxed=False)
    assert row.get("final_answer") == answer, row.get("error")
    json.dumps(row)
