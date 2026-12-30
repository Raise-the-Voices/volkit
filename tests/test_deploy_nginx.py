"""The nginx step of the deploy cannot take the app, or the server's other sites, down with it.

Read as text: neither PyYAML nor Jinja is a dependency of this project.
"""

import os
import re
import subprocess
from pathlib import Path

import pytest

DEPLOY = Path(__file__).resolve().parent.parent / "deploy"
PLAYBOOK = (DEPLOY / "ansible" / "playbook.yml").read_text()
SITE = (DEPLOY / "ansible" / "templates" / "nginx.conf.j2").read_text()


def run_with(folder, fakes, command, **env):
    """Run a command with programs of the test's own in front of the real ones."""
    for name, body in fakes.items():
        (folder / name).write_text(f"#!/bin/sh\n{body}\n")
        (folder / name).chmod(0o755)
    return subprocess.run(command, capture_output=True, text=True,
                          env={**os.environ, "PATH": f"{folder}:{os.environ['PATH']}", **env})


def test_nginx_comes_after_the_app_is_running():
    """Before it, a refused file would stop the deploy with the new code on the disk and the
    old version running."""
    assert PLAYBOOK.index("- name: Running\n") < PLAYBOOK.index("- name: nginx site\n")


def test_the_site_is_checked_and_put_back_when_nginx_refuses_it():
    step = PLAYBOOK.split("    - name: nginx\n", 1)[1].split("\n    # Sessions past", 1)[0]
    block, rescue = step.split("      rescue:\n", 1)
    assert "backup: true" in block and "command: nginx -t" in block
    assert "volkit_site.backup_file" in rescue and "fail:" in rescue


def test_no_proxy_is_trusted_until_the_server_names_one():
    """The visitor's address is believed from a named proxy only: by default from nobody."""
    assert re.search(r'^    volkit_trusted_proxy: ""$', PLAYBOOK, re.MULTILINE)
    example = (DEPLOY / "ansible" / "example-vars.yml").read_text()
    assert re.search(r'^volkit_trusted_proxy: ""$', example, re.MULTILINE)
    guarded = SITE.split("{% if volkit_trusted_proxy %}", 1)[1].split("{% endif %}", 1)[0]
    assert "real_ip_header" in guarded
    assert SITE.count("set_real_ip_from") == guarded.count("set_real_ip_from") == 1


def test_only_a_guess_at_the_password_is_counted():
    assert re.search(r'map \$request_method \$volkit_login_guess \{\s*default "";\s*POST\s+\$binary_remote_addr;', SITE)
    # Its own zone name: servers run a "volkit_admin_login" zone with another key, and a running
    # nginx refuses a zone whose key changed, though `nginx -t` passes.
    assert "limit_req_zone $volkit_login_guess zone=volkit_admin_guess:" in SITE
    assert "limit_req zone=volkit_admin_guess " in SITE


def test_the_update_script_asks_again_when_nothing_answers(tmp_path):
    """curl fails when the connection is refused, and `set -e` ended the script on the first try."""
    script = (DEPLOY / "update-volkit.sh").read_text()
    loop = "for i in" + script.split("\nfor i in", 1)[1]
    ran = run_with(tmp_path, {"curl": "printf 000; exit 7", "sleep": "echo waited"},
                   ["bash", "-c", "set -euo pipefail\n" + loop])
    assert ran.returncode == 1
    assert ran.stdout.count("waited") == 20
    assert "volkit not answering: 000" in ran.stderr


def test_the_app_is_told_the_visitor_came_over_https():
    """nginx listens on port 80 behind the server that holds the certificate. Without the
    header the app reads every request as plain HTTP."""
    proxied = SITE.count("proxy_pass http://127.0.0.1:")
    assert proxied and SITE.count("proxy_set_header X-Forwarded-Proto https;") == proxied


@pytest.mark.parametrize("answer", ["502", "500", "400"])
def test_the_update_script_calls_only_a_200_up(tmp_path, answer):
    script = (DEPLOY / "update-volkit.sh").read_text()
    loop = "for i in" + script.split("\nfor i in", 1)[1]
    ran = run_with(tmp_path, {"curl": f"printf {answer}", "sleep": ":"}, ["bash", "-c", "set -euo pipefail\n" + loop])
    assert ran.returncode == 1 and f"volkit not answering: {answer}" in ran.stderr


def test_the_update_script_deploys_the_commit_it_is_given(tmp_path):
    """Run whole, with real git and a playbook and a site of the test's own."""
    def git(where, *args):
        return subprocess.run(["git", "-C", where, "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    origin, checkout = tmp_path / "origin", tmp_path / "checkout"
    origin.mkdir()
    git(origin, "init", "-q", "-b", "main")
    git(origin, "commit", "-q", "--allow-empty", "-m", "tested")
    tested = git(origin, "rev-parse", "HEAD")
    subprocess.run(["git", "clone", "-q", origin, checkout], check=True)
    git(origin, "commit", "-q", "--allow-empty", "-m", "newer")
    newer = git(origin, "rev-parse", "HEAD")

    fakes = {"ansible-playbook": 'echo "playbook $*"', "curl": "printf 200"}
    for given, deployed in (([tested], tested), ([], newer)):
        ran = run_with(tmp_path, fakes, ["bash", DEPLOY / "update-volkit.sh", *given], VOLKIT_SRC=str(checkout))
        assert ran.returncode == 0, ran.stderr
        assert git(checkout, "rev-parse", "HEAD") == deployed
        assert f"-e volkit_version={deployed}" in ran.stdout
