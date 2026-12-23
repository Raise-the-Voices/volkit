"""The nginx step of the deploy cannot take the app, or the server's other sites, down with it.

Read as text: neither PyYAML nor Jinja is a dependency of this project.
"""

from pathlib import Path

DEPLOY = Path(__file__).resolve().parent.parent / "deploy"
PLAYBOOK = (DEPLOY / "ansible" / "playbook.yml").read_text()


def test_nginx_comes_after_the_app_is_running():
    """Before it, a refused file would stop the deploy with the new code on the disk and the
    old version running."""
    assert PLAYBOOK.index("- name: Running\n") < PLAYBOOK.index("- name: nginx site\n")


def test_the_site_is_checked_and_put_back_when_nginx_refuses_it():
    step = PLAYBOOK.split("    - name: nginx\n", 1)[1].split("\n    # Sessions past", 1)[0]
    block, rescue = step.split("      rescue:\n", 1)
    assert "backup: true" in block and "command: nginx -t" in block
    assert "volkit_site.backup_file" in rescue and "fail:" in rescue
