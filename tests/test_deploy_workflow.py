"""The deploy runs only what was pushed to this repository.

A fork's pull request runs CI too, and its branch may be called main. Read as text:
PyYAML is not a dependency of this project.
"""

import re
from pathlib import Path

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
