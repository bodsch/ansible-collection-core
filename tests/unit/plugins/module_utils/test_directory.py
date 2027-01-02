# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core module_utils/directory: create_directory, fix_ownership

Used here by facts, pip_requirements and openvpn_client_certificate, and by many other
bodsch collections (docker, nginx, cloud, ...). Directories and modes are real; only
os.chown is replaced, because changing ownership needs root.
"""

from __future__ import annotations

import os

import pytest

from ansible_collections.bodsch.core.plugins.module_utils import directory as mod


@pytest.fixture
def chown_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(mod.os, "chown", lambda path, uid, gid: calls.append((str(path), uid, gid)))
    return calls


def _mode(path):
    return oct(os.stat(path).st_mode & 0o7777)


# --- create_directory -------------------------------------------------------------


def test_create_directory_creates_parents(tmp_path):
    target = tmp_path / "a" / "b"
    assert mod.create_directory(str(target)) is True
    assert target.is_dir()


@pytest.mark.parametrize("mode", ["0750", "750", 750])
def test_create_directory_mode_as_string_or_int(tmp_path, mode):
    """An int mode used to raise TypeError (int(750, base=8))."""
    target = tmp_path / "d"
    mod.create_directory(str(target), mode=mode)
    assert _mode(target) == "0o750"


def test_create_directory_owner_without_group(tmp_path, chown_calls):
    """Used to change nothing: chown ran only when owner AND group were truthy."""
    mod.create_directory(str(tmp_path / "d"), owner=1000)
    assert chown_calls == [(str(tmp_path / "d"), 1000, -1)]


def test_create_directory_group_without_owner(tmp_path, chown_calls):
    mod.create_directory(str(tmp_path / "d"), group=1000)
    assert chown_calls == [(str(tmp_path / "d"), -1, 1000)]


def test_create_directory_root_is_a_valid_owner(tmp_path, chown_calls):
    """uid/gid 0 used to be treated as 'not given'."""
    mod.create_directory(str(tmp_path / "d"), owner="root", group="root")
    assert chown_calls == [(str(tmp_path / "d"), 0, 0)]


def test_create_directory_without_owner_and_group_does_not_chown(tmp_path, chown_calls):
    mod.create_directory(str(tmp_path / "d"))
    assert chown_calls == []


# --- fix_ownership ----------------------------------------------------------------


def test_fix_ownership_with_defaults_does_nothing(tmp_path, chown_calls):
    """The default force_mode=False used to end in UnboundLocalError (and a print)."""
    target = tmp_path / "d"
    target.mkdir(mode=0o755)
    before = _mode(target)

    assert mod.fix_ownership(str(target)) == (False, None)
    assert _mode(target) == before
    assert chown_calls == []


@pytest.mark.parametrize("mode", ["0700", "700", 700])
def test_fix_ownership_changes_the_mode(tmp_path, mode):
    target = tmp_path / "d"
    target.mkdir(mode=0o755)

    changed, error = mod.fix_ownership(str(target), force_mode=mode)

    assert (changed, error) == (True, None)
    assert _mode(target) == "0o700"


def test_fix_ownership_same_mode_is_unchanged(tmp_path):
    target = tmp_path / "d"
    target.mkdir()
    os.chmod(target, 0o750)
    assert mod.fix_ownership(str(target), force_mode="0750") == (False, None)


def test_fix_ownership_invalid_mode_reports_an_error(tmp_path, capsys):
    """Used to print() into the module output and then raise UnboundLocalError."""
    target = tmp_path / "d"
    target.mkdir(mode=0o755)

    changed, error = mod.fix_ownership(str(target), force_mode="u=rwx")

    assert changed is False
    assert "u=rwx" in error
    assert _mode(target) == "0o755"
    assert capsys.readouterr().out == ""


def test_fix_ownership_missing_directory(tmp_path):
    assert mod.fix_ownership(str(tmp_path / "missing"), force_mode="0700") == (False, None)


# --- create_directory_tree (bodsch.docker container_mounts) -----------------------


def test_create_directory_tree(tmp_path, chown_calls):
    created = tmp_path / "data"
    skipped = tmp_path / "skip"
    tree = [
        {"source": str(created), "source_handling": {"mode": "0750", "owner": 1000}},
        {"source": str(skipped), "source_handling": {"create": False}},
    ]
    state = [
        {str(created): {"owner": None, "group": 33}},
        {str(skipped): {"owner": None, "group": None}},
    ]

    mod.create_directory_tree(tree, state)

    assert _mode(created) == "0o750"
    assert not skipped.exists()
    # group not forced: the current group from the state is kept
    assert chown_calls == [(str(created), 1000, 33)]
