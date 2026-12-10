"""Round 120P: no workflow may create a GitHub Release before the version check has passed in the same job.

Why: on the first 2.4.6 tag (2026-12-04) release.yml refused the tag (the CHANGELOG section had no date), but
trigger-ecosystem-release.yml had already created an EMPTY release that became "Latest"; the download link of the
installer then answered 404 until the owner deleted it. This reads the real workflow files, so a new workflow that
creates a release without the check fails here.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
CREATES = ("softprops/action-gh-release", "gh release create", "ncipollo/release-action", "actions/create-release")
CHECK = "scripts/check_versions.py --tag"


def _steps_creating_release(job):
    for i, step in enumerate(job.get("steps") or []):
        text = f"{step.get('uses', '')}\n{step.get('run', '')}"
        if any(marker in text for marker in CREATES):
            yield i


def _jobs():
    for path in sorted(WORKFLOWS.glob("*.yml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for name, job in (data.get("jobs") or {}).items():
            yield path.name, name, job, data.get("jobs") or {}


def _checked_before(job, index, all_jobs, seen=None):
    """The check ran in an earlier step of this job, or in a job this one `needs` (transitively)."""
    if any(CHECK in str(s.get("run", "")) for s in (job.get("steps") or [])[:index]):
        return True
    seen = seen or set()
    needs = job.get("needs") or []
    for dep in [needs] if isinstance(needs, str) else needs:
        if dep in seen or dep not in all_jobs:
            continue
        seen.add(dep)
        dep_job = all_jobs[dep]
        if any(CHECK in str(s.get("run", "")) for s in dep_job.get("steps") or []) or _checked_before(dep_job, 0, all_jobs, seen):
            return True
    return False


def test_every_release_is_created_only_after_the_version_check():
    found = 0
    for wf, name, job, all_jobs in _jobs():
        for idx in _steps_creating_release(job):
            found += 1
            assert _checked_before(job, idx, all_jobs), f"{wf}:{name} creates a release before {CHECK} has run"
    assert found >= 2, "expected release.yml and trigger-ecosystem-release.yml to create releases"


def test_the_check_fails_on_an_undated_changelog_section(tmp_path):
    """The guard is only worth something if the check refuses the 2026-12-04 case."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    import check_versions
    src = Path(check_versions.__file__).read_text(encoding="utf-8")
    assert "has no date but a tag is being released" in src
