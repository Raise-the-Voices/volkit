"""The nginx step of the deploy cannot take the app, or the server's other sites, down with it.

Read as text: neither PyYAML nor Jinja is a dependency of this project.
"""

import os
import re
import subprocess
from pathlib import Path

DEPLOY = Path(__file__).resolve().parent.parent / "deploy"
PLAYBOOK = (DEPLOY / "ansible" / "playbook.yml").read_text()
SITE = (DEPLOY / "ansible" / "templates" / "nginx.conf.j2").read_text()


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
    for name, body in {"curl": "printf 000; exit 7", "sleep": "echo waited"}.items():
        (tmp_path / name).write_text(f"#!/bin/sh\n{body}\n")
        (tmp_path / name).chmod(0o755)
    ran = subprocess.run(["bash", "-c", "set -euo pipefail\n" + loop], capture_output=True, text=True,
                         env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"})
    assert ran.returncode == 1
    assert ran.stdout.count("waited") == 20
    assert "volkit not answering: 000" in ran.stderr
