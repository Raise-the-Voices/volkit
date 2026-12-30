"""The deploy's variables: every one a template reads has a default in the playbook.

The playbook's vars block is the default for every variable. A variable the
template reads but the playbook does not name is undefined on a server whose
vars.yml is older than the template, and Ansible stops the deploy there:

    TASK [Settings] ***
    fatal: [localhost]: FAILED! => AnsibleUndefinedVariable: 'volkit_x' is undefined

So a new setting added to a template must come with a default in the playbook,
or the deploy stops on every server that was deployed before it.

These files are read as text, not as YAML: PyYAML is not a dependency of this
project, and the shapes read here are simple enough to read without it.
"""

import re
from pathlib import Path

import pytest

DEPLOY = Path(__file__).resolve().parent.parent / "deploy"
ANSIBLE = DEPLOY / "ansible"
PLAYBOOK = ANSIBLE / "playbook.yml"
TEMPLATES = ANSIBLE / "templates"

# The variables the playbook's comment says are required: the server's vars.yml
# must carry them, so they have no default.
REQUIRED = {
    "volkit_host",
    "volkit_database_url",
    "volkit_database_url_owner",
    "volkit_secret_key",
    "volkit_oidc_client_id",
    "volkit_oidc_client_secret",
}


def playbook_defaults():
    """The variables the playbook's vars block gives a default."""
    text = PLAYBOOK.read_text()
    # The vars block is the indented "name: value" pairs before "tasks:".
    block = text.split("  tasks:", 1)[0]
    return set(re.findall(r"^    (\w+):", block, re.MULTILINE))


def template_variables():
    """The variables every template reads."""
    found = set()
    for path in sorted(TEMPLATES.glob("*.j2")):
        found |= set(re.findall(r"\{\{\s*(\w+)\s*\}\}", path.read_text()))
    return found


def test_every_variable_a_template_reads_has_a_default():
    """A variable a template reads and the playbook does not name stops the
    deploy on any server deployed before that variable was added."""
    missing = template_variables() - playbook_defaults() - REQUIRED
    assert not missing, (
        "these variables are read by a template but have no default in "
        f"{PLAYBOOK.name}: {', '.join(sorted(missing))}"
    )


def test_the_required_variables_have_no_default():
    """The playbook's comment lists the variables it does not default: the
    server's vars.yml must carry them. If one of them grows a default, the
    comment and the playbook disagree, and a server missing it would deploy
    with the default instead of failing."""
    named = playbook_defaults()
    assert not (REQUIRED & named), (
        f"these are said to be required but have a default: {sorted(REQUIRED & named)}"
    )


def test_the_example_vars_file_names_every_optional_variable():
    """example-vars.yml is the template for the server's vars.yml. A variable
    the playbook defaults is one the server need not carry, so it is not in the
    example; every other one the templates read must be there."""
    text = (ANSIBLE / "example-vars.yml").read_text()
    example = set(re.findall(r"^(\w+):", text, re.MULTILINE))
    expected = template_variables() - playbook_defaults() - REQUIRED
    missing = expected - example
    assert not missing, (
        "these variables are in the templates but not in example-vars.yml: "
        f"{', '.join(sorted(missing))}"
    )


def test_the_boards_tag_is_empty_in_every_file_that_names_it():
    """The tag is optional: empty means no filter. A default of any word in the
    playbook, the example or the environment file would quietly filter."""
    assert re.search(r'^    volkit_task_board_tag: ""$', PLAYBOOK.read_text(), re.MULTILINE)
    assert re.search(r'^volkit_task_board_tag: ""$', (ANSIBLE / "example-vars.yml").read_text(), re.MULTILINE)
    env_example = (PLAYBOOK.parent.parent.parent / ".env.example").read_text()
    assert re.search(r"^VOLKIT_TASK_BOARD_TAG=$", env_example, re.MULTILINE)


def tasks_of(text):
    """The names of the playbook's tasks, in order, and each one's own lines."""
    parts = re.split(r"^ +- name: (.+)$", text.split("\n  tasks:", 1)[1], flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2]))


def test_the_playbook_installs_the_deploy_script():
    """The installed copy cannot replace itself, so the playbook does it, before a step that may fail."""
    tasks = tasks_of(PLAYBOOK.read_text())
    assert "dest: /usr/local/sbin/update-volkit" in tasks["Deploy script"]
    assert list(tasks).index("Deploy script") < list(tasks).index("Code")
    assert (ANSIBLE / ".." / "update-volkit.sh").exists()


def test_the_app_is_restarted_on_every_deploy():
    """A restart asked for by a change is lost when a later step fails, and the
    next deploy finds nothing changed: the restart depends on no change."""
    text = PLAYBOOK.read_text()
    assert "state: restarted" in tasks_of(text)["Running"]
    assert "restart volkit" not in text


def test_a_failed_deploy_puts_the_code_back():
    text = PLAYBOOK.read_text()
    block, rescue = text.split("\n      rescue:\n", 1)
    assert "- name: Migrate\n" in block and "- name: Collect static, seed\n" in block
    assert 'git reset --hard "{{ volkit_code.before }}"' in rescue
    assert "fail:" in tasks_of(text)["Say what failed"], "a failed deploy must not look like a good one"


def test_the_service_gives_the_app_only_what_it_needs():
    unit = (TEMPLATES / "volkit.service.j2").read_text().splitlines()
    for line in (
        "Restart=on-failure",
        "RestartSec=5",
        "NoNewPrivileges=true",
        "PrivateTmp=true",
        "PrivateDevices=true",
        # The app writes under its own folder in /opt, which "strict" would make read only.
        "ProtectSystem=full",
        "ProtectKernelTunables=true",
        "ProtectKernelModules=true",
        "ProtectControlGroups=true",
        "RestrictSUIDSGID=true",
        "LockPersonality=true",
        "UMask=0077",
    ):
        assert line in unit
    families = next(line for line in unit if line.startswith("RestrictAddressFamilies="))
    assert {"AF_UNIX", "AF_INET", "AF_INET6"} <= set(families.split("=", 1)[1].split())


def test_an_app_installed_under_home_is_not_hidden_from_itself():
    unit = (TEMPLATES / "volkit.service.j2").read_text()
    rule = next(line for line in unit.splitlines() if line.startswith("ProtectHome="))
    pattern = re.search(r"match\('(.+)'\)", rule).group(1)
    assert rule.startswith("ProtectHome={{ 'false' if") and rule.endswith("else 'true' }}")
    for path in ("/home/aya/volkit", "/root/volkit", "/run/user/1/volkit"):
        assert re.match(pattern, path)
    for path in ("/opt/volkit", "/srv/home/volkit", "/homes/volkit"):
        assert not re.match(pattern, path)


def test_the_database_is_copied_every_night():
    tasks = tasks_of(PLAYBOOK.read_text())
    assert "dest: /usr/local/sbin/volkit-backup" in tasks["Backup script"]
    assert "[volkit-backup.service, volkit-backup.timer]" in tasks["Nightly backup units"]
    assert "name: volkit-backup.timer, enabled: true, state: started" in tasks["Nightly backup"]
    # A timer that cannot start must not keep the new version down.
    assert list(tasks).index("Running") < list(tasks).index("Nightly backup")
    timer = (TEMPLATES / "volkit-backup.timer.j2").read_text()
    assert "OnCalendar=*-*-* 03:10:00" in timer and "Persistent=true" in timer
    service = (TEMPLATES / "volkit-backup.service.j2").read_text()
    assert "/backups 14 nightly-\n" in service, "the nightly copies have a name of their own"


def test_the_backups_never_put_the_database_password_in_the_open():
    tasks = tasks_of(PLAYBOOK.read_text())
    address = tasks["Nightly backup's database address"]
    assert 'owner: root, group: root, mode: "0600"' in address and "diff: false" in address
    deploy = tasks["Back up the database"]
    # An address on the command line is read by anyone with ps.
    assert "_url" not in re.search(r"command: (.+)", deploy).group(1)
    assert "no_log: true" in deploy
    assert "database_url" not in (TEMPLATES / "volkit-backup.service.j2").read_text()


def test_the_deploy_applies_the_admins_the_settings_name():
    text = PLAYBOOK.read_text()
    order = list(tasks_of(text))
    assert "manage.py sync_admins" in text.split("\n      rescue:\n")[0]
    assert order.index("Settings") < order.index("Migrate") < order.index("Admins as the settings say")


def test_clearing_old_sessions_cannot_fail_a_deploy():
    tasks = tasks_of(PLAYBOOK.read_text())
    assert "manage.py clearsessions" in tasks["Old sessions"]
    assert "ignore_errors: true" in tasks["Old sessions"]
    assert list(tasks).index("Running") < list(tasks).index("Old sessions")


def test_the_server_never_runs_in_debug():
    assert re.search(r"^DEBUG=false$", (TEMPLATES / "env.j2").read_text(), re.MULTILINE)


def test_the_database_is_copied_before_it_is_migrated():
    tasks = tasks_of(PLAYBOOK.read_text())
    order = list(tasks)
    assert order.index("Migrations to apply") < order.index("Back up the database") < order.index("Migrate")
    assert "register: volkit_plan" in tasks["Migrations to apply"]
    when = re.search(r"^ +when: (.+)$", tasks["Back up the database"], re.MULTILINE).group(1)
    assert when == "\"'No planned migration operations' not in volkit_plan.stdout\""


@pytest.mark.parametrize("name", [
    "Put the code back", "Put the Python environment back", "Put the static files back"])
def test_a_failed_deploy_puts_back_what_was_running(name):
    """Skipped only on a first deploy, where there was nothing before."""
    task = tasks_of(PLAYBOOK.read_text())[name]
    assert "when: volkit_code.before | default('', true) | length > 0\n" in task
