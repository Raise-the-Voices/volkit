"""The deploy runs only what was pushed to this repository.

A fork's pull request runs CI too, and its branch may be called main. Read as text:
PyYAML is not a dependency of this project.
"""

import os
import re
import subprocess
import textwrap
from pathlib import Path

import pytest

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"
DEPLOY = WORKFLOWS / "deploy.yml"


def test_an_automatic_deploy_needs_a_push_to_this_repository():
    condition = " ".join(DEPLOY.read_text().split("    if: >-")[1].split("    runs-on:")[0].split())
    assert condition == (
        "github.event_name == 'workflow_dispatch' || "
        "(github.event.workflow_run.conclusion == 'success' && "
        "github.event.workflow_run.event == 'push' && "
        "github.event.workflow_run.head_repository.full_name == github.repository)"
    )


def test_every_workflow_gets_a_token_that_only_reads():
    """Without the block a workflow gets whatever the repository's default is."""
    for path in WORKFLOWS.glob("*.yml"):
        text = path.read_text()
        assert "\npermissions:\n  contents: read\n\n" in text, path.name
        assert ": write" not in text, path.name


def test_an_advisory_never_holds_back_a_deploy():
    """The deploy waits for the workflow called CI, so the audit is not in it."""
    assert "workflows: [CI]" in DEPLOY.read_text()
    assert "pip-audit" not in (WORKFLOWS / "ci.yml").read_text()
    assert "\nname: Audit\n" in (WORKFLOWS / "audit.yml").read_text()


def test_every_action_is_pinned_to_a_commit():
    """A tag can be moved to other code, and the deploy's action is given the server's key."""
    for path in WORKFLOWS.glob("*.yml"):
        for used in re.findall(r"uses: (.+)", path.read_text()):
            assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}  # v\d+\.\d+\.\d+", used), f"{path.name}: {used}"


def test_the_one_check_waits_for_every_part_of_ci():
    """`checks` is the name main can require: a part it does not wait for could fail unseen."""
    ci = (WORKFLOWS / "ci.yml").read_text()
    jobs = re.findall(r"^  ([\w-]+):$", ci[ci.index("\njobs:\n"):], re.M)
    needs = re.search(r"^    needs: \[(.+)\]$", ci, re.M).group(1).split(", ")
    assert sorted([*needs, "checks"]) == sorted(jobs)
    assert "    if: always()\n" in ci[ci.index("\n  checks:\n"):]


@pytest.mark.parametrize("event, given, deployed", [
    ("workflow_run", "", "a" * 40),
    ("workflow_dispatch", "b" * 40, "b" * 40),
    ("workflow_dispatch", "", "main"),
])
def test_an_automatic_deploy_runs_the_commit_that_was_tested(tmp_path, event, given, deployed):
    """The step that picks the commit, run as the workflow runs it. The branch's tip moves
    while CI runs, so an automatic deploy never takes it."""
    text = DEPLOY.read_text()
    step = text.split("- name: The commit to deploy\n", 1)[1].split("- name: Run the update script", 1)[0]
    script = textwrap.dedent(step.split("run: |\n", 1)[1])
    subprocess.run(["bash", "-c", script], check=True, capture_output=True, env={
        "PATH": os.environ["PATH"], "GITHUB_OUTPUT": str(tmp_path / "out"),
        "EVENT_NAME": event, "INPUT_REF": given, "RUN_SHA": "a" * 40})
    assert (tmp_path / "out").read_text() == f"ref={deployed}\n"
    assert "RUN_SHA: ${{ github.event.workflow_run.head_sha }}" in step
    assert "script: sudo /usr/local/sbin/update-volkit ${{ steps.version.outputs.ref }}\n" in text
