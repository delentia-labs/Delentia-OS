"""
PL1 Amendment 7 probe switch (research/REPEAT_MESSAGE_PROBE_CRITERIA_R120.md): unset, the history text and the repeat nudge are byte for byte what the code
before the switch produced (checked against that code, a pinned copy of it in tests/fixtures/repeat_probe); set, the candidates say what they claim.
"""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import importlib.util
from pathlib import Path

import pytest

from rct_control_plane import autonomous_loop as al
from rct_control_plane.autonomous_loop import LoopStep

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def before(tmp_path_factory):
    # the loop as it was at e66b054b, before the switch existed. A pinned copy, not `git show`: CI checks out without history.
    source = (Path(__file__).parent / "fixtures" / "repeat_probe" / "autonomous_loop_before_switch.py.txt").read_text(encoding="utf-8")
    path = tmp_path_factory.mktemp("old") / "autonomous_loop_before.py"
    path.write_text(source, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("autonomous_loop_before", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["autonomous_loop_before"] = module          # dataclasses look their module up while the class is built
    spec.loader.exec_module(module)
    return module


READ = {"relative_path": "notes.txt"}
RESULT = {"content": "The release date is 14 March.", "path": "notes.txt"}


def histories():
    same = [LoopStep(1, "delentia_read_repo_file", READ, RESULT, "r"), LoopStep(2, "delentia_read_repo_file", READ, RESULT, "r")]
    mixed = [LoopStep(1, "delentia_list_repo_files", {}, {"files": ["notes.txt"]}, "r"), LoopStep(2, "delentia_read_repo_file", READ, RESULT, "r"),
             LoopStep(3, "delentia_read_repo_file", READ, RESULT, "r")]
    no_repeat = [LoopStep(1, "delentia_read_repo_file", READ, RESULT, "r"), LoopStep(2, "delentia_read_repo_file", {"relative_path": "b.txt"}, {"content": "x"}, "r")]
    after_write = [LoopStep(1, "delentia_read_repo_file", READ, RESULT, "r"), LoopStep(2, "delentia_write_repo_file", {"relative_path": "notes.txt", "content_text": "y"}, {"ok": True}, "r"),
                   LoopStep(3, "delentia_read_repo_file", READ, RESULT, "r")]
    return [same, mixed, no_repeat, after_write]


@pytest.mark.parametrize("index", range(4))
def test_unset_is_byte_identical_to_the_code_before_the_switch(before, monkeypatch, index):
    monkeypatch.delenv(al.REPEAT_MESSAGE_ENV, raising=False)
    h = histories()[index]
    assert al.render_history(h) == before.render_history(h)
    assert al._detect_repeated_call(h) == before._detect_repeated_call(h)


@pytest.mark.parametrize("value", ["", "x", "A B", "none"])
def test_unknown_values_mean_unset(before, monkeypatch, value):
    monkeypatch.setenv(al.REPEAT_MESSAGE_ENV, value)
    for h in histories():
        assert al.render_history(h) == before.render_history(h)
        assert al._detect_repeated_call(h) == before._detect_repeated_call(h)


def test_candidate_a_says_the_repeat_in_words(monkeypatch):
    monkeypatch.setenv(al.REPEAT_MESSAGE_ENV, "a")
    text = al.render_history(histories()[1])
    assert "Iteration 3: the same call as iteration 2" in text and "[delta vs" not in text.splitlines()[-1]
    assert al.render_history(histories()[2]).splitlines()[-1].startswith("Iteration 2: ")   # not a repeat: unchanged kind of line


def test_candidate_b_names_the_iteration_that_holds_the_answer(monkeypatch):
    monkeypatch.setenv(al.REPEAT_MESSAGE_ENV, "b")
    nudge = al._detect_repeated_call(histories()[1])
    assert "repeated iteration 2 exactly" in nudge and "already in iteration 2" in nudge
    assert al._detect_repeated_call(histories()[3]) == ""        # Amendment 4 A2 still holds: a write in between is not a loop
    assert al._detect_repeated_call(histories()[2]) == ""
