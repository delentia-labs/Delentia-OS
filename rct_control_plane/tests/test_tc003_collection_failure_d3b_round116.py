"""D3b (research/TC003_TEST_DETAIL_D3B_CRITERIA_R116.md): a collection failure shows pytest's real error with relative paths, named like a test file
(U0n-deepseek seed 5013 saw only 'collection failure' after it removed order_total from pricing.py)."""
from __future__ import annotations

import os
from pathlib import Path

from research.daaes import tc003


def _broken_package(root: Path) -> None:
    tc003.make_workspace(root)
    pricing = root / "ledgercalc" / "pricing.py"
    pricing.write_text(pricing.read_text(encoding="utf-8").split("def order_total")[0], encoding="utf-8")


def test_e1_to_e3_a_broken_import_shows_the_real_error_without_absolute_paths(tmp_path):
    root = tmp_path / "ws"
    _broken_package(root)
    out = tc003.TestRunner(root, "F0")()
    assert out["ok"] is False and out["failures"], out
    names = {f["test"] for f in out["failures"]}
    assert names == {"tests/test_pricing.py", "tests/test_refunds.py"}                                     # E3
    for f in out["failures"]:
        assert "ImportError: cannot import name 'order_total'" in f["message"], f                         # E1
        for absolute in (str(root.resolve()), str(root), str(Path.home())):
            assert absolute not in f["message"], f                                                         # E2
        assert not os.path.isabs(f["where"]), f


def test_e4_an_ordinary_failure_keeps_its_message(tmp_path):
    root = tmp_path / "ws"
    tc003.make_workspace(root)
    out = tc003.TestRunner(root, "F0")()
    assert out["failures"] and all(f["message"] != "collection failure" and f["test"].count("::") == 1 for f in out["failures"])
