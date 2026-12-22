"""The deploy runs only what was pushed to this repository.

A fork's pull request runs CI too, and its branch may be called main. Read as text:
PyYAML is not a dependency of this project.
"""

from pathlib import Path

DEPLOY = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "deploy.yml"


def test_an_automatic_deploy_needs_a_push_to_this_repository():
    condition = " ".join(DEPLOY.read_text().split("    if: >-")[1].split("    runs-on:")[0].split())
    assert condition == (
        "github.event_name == 'workflow_dispatch' || "
        "(github.event.workflow_run.conclusion == 'success' && "
        "github.event.workflow_run.event == 'push' && "
        "github.event.workflow_run.head_repository.full_name == github.repository)"
    )
