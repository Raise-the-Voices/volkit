"""The repository is public: it says what a server is for, never its internal address or number."""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
INTERNAL = re.compile(r"\b10\.0\.0\.\d{1,3}\b|\bVM ?#?\d+\b")


def test_no_file_names_an_internal_address_or_a_vm():
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True)
    if listed.returncode:
        pytest.skip("not a git checkout")
    found = []
    for name in filter(None, listed.stdout.split("\0")):
        path = ROOT / name
        if "/vendor/" in name or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # a font or a picture
        found += [f"{name}: {match.group()}" for match in INTERNAL.finditer(text)]
    assert not found, found


def test_the_check_knows_what_it_looks_for():
    assert INTERNAL.search("postgres://u@10.0.0." + "7:5432/x") and INTERNAL.search("on VM " + "9.")
    assert not INTERNAL.search("version 10.0.1.2, a VM, vm.runInContext")
