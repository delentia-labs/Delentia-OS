"""research/PL1_FREEZE_SETTINGS_BEFORE_U1_R116.md: the freeze and the register record the Guard-mode settings of #354 and DELENTIA_EPISODE_MAX_TOKENS;
a name that looks like a secret is still never recorded."""
from __future__ import annotations

import pytest

from research import paid_run_freeze, results_register

GUARD = ("DELENTIA_AUTONOMY_MODE", "DELENTIA_AUTONOMY_RUN", "DELENTIA_AUTONOMY_FILE")


def _frozen_now():
    return {"format": paid_run_freeze.FORMAT, "code": {"sha": "0" * 40}, "config": results_register.config_snapshot()["env"]}


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setattr(paid_run_freeze, "code_state", lambda: {"sha": "0" * 40, "dirty": False})
    for name in (*GUARD, "DELENTIA_EPISODE_MAX_TOKENS", "DELENTIA_API_TOKEN"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize("name,value", [("DELENTIA_AUTONOMY_MODE", "strict"), ("DELENTIA_AUTONOMY_RUN", "strict"), ("DELENTIA_AUTONOMY_FILE", "C:/x/autonomy_modes.json")])
def test_f1_a_guard_setting_is_recorded_and_a_freeze_without_it_is_refused(monkeypatch, name, value):
    frozen = _frozen_now()                                             # written with the setting unset
    monkeypatch.setenv(name, value)
    assert results_register.config_snapshot()["env"].get(name) == value
    assert any(name in d for d in paid_run_freeze.check(frozen))


def test_f2_the_episode_token_cap_is_recorded_but_a_secret_name_never_is(monkeypatch):
    monkeypatch.setenv("DELENTIA_EPISODE_MAX_TOKENS", "200000")
    monkeypatch.setenv("DELENTIA_API_TOKEN", "must-never-be-recorded")
    monkeypatch.setattr(results_register, "CONFIG_ENV", (*results_register.CONFIG_ENV, "DELENTIA_API_TOKEN"))
    env = results_register.config_snapshot()["env"]
    assert env.get("DELENTIA_EPISODE_MAX_TOKENS") == "200000"
    assert "DELENTIA_API_TOKEN" not in env and "must-never-be-recorded" not in str(results_register.config_snapshot())


def test_f3_an_old_freeze_still_passes_when_none_of_the_new_settings_is_set():
    """The mock freeze lacks the other fields, so check() names those; none of its differences may name a setting."""
    differences = paid_run_freeze.check(_frozen_now())
    assert not [d for d in differences if "DELENTIA_" in d or "DAAES_" in d], differences
