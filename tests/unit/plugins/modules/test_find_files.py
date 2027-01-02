# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.find_files through main() against real files in a temp dir."""

from __future__ import annotations

import hashlib
import importlib
import os

import pytest

from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main

MODULE = "ansible_collections.bodsch.core.plugins.modules.find_files"


def run(**args):
    return run_module_main(importlib.import_module(MODULE), args)


@pytest.fixture
def tree(tmp_path):
    (tmp_path / "file").write_text("hello\n")
    os.chmod(tmp_path / "file", 0o640)
    (tmp_path / "dir").mkdir()
    os.symlink(tmp_path / "file", tmp_path / "link")
    return tmp_path


def test_existing_and_missing(tree):
    result = run(file_list=[str(tree / "file"), str(tree / "missing")])
    first, second = result.result["stat"]
    assert result.result["changed"] is False
    assert (first["exists"], first["mode"], first["size"], first["uid"]) == (True, "0640", 6, os.getuid())
    assert "checksum" not in first
    assert second == {"exists": False, "path": str(tree / "missing")}


def test_follow(tree):
    link = str(tree / "link")
    assert run(file_list=[link]).result["stat"][0]["size"] == len(str(tree / "file"))  # the link itself
    assert run(file_list=[link], follow=True).result["stat"][0]["size"] == 6  # its target


def test_checksum_for_regular_files_only(tree):
    result = run(names=[str(tree / "file"), str(tree / "dir")], get_checksum=True, checksum="sha512")
    file_entry, dir_entry = result.result["stat"]
    assert file_entry["checksum"] == hashlib.sha512(b"hello\n").hexdigest()
    assert file_entry["checksum_algorithm"] == "sha512"
    assert "checksum" not in dir_entry


@pytest.mark.skipif(os.geteuid() == 0, reason="root can stat everything")
def test_unreadable_path_reports_the_error(tree):
    """A path behind a directory without permissions was reported as missing, without a reason."""
    locked = tree / "locked"
    locked.mkdir()
    (locked / "secret").write_text("x")
    os.chmod(locked, 0)
    try:
        entry = run(file_list=[str(locked / "secret")]).result["stat"][0]
    finally:
        os.chmod(locked, 0o700)
    assert entry["exists"] is False
    assert entry["error"].startswith("PermissionError: ")  # text is localized


def test_invalid_algorithm_is_rejected(tree):
    result = run(file_list=[str(tree / "file")], get_checksum=True, checksum_algorithm="md5")
    assert result.failed and "checksum_algorithm" in result.result["msg"]


def test_home_is_expanded(tree, monkeypatch):
    """file_list was a list of str: "~/file" was looked up literally and reported as missing."""
    monkeypatch.setenv("HOME", str(tree))
    monkeypatch.chdir(tree)
    result = run(file_list=["~/file"])
    assert result.result["stat"][0]["exists"] is True


def test_file_type_flags(tree):
    """There was no way to tell a directory from a file or a symlink."""
    entries = run(file_list=[str(tree / "file"), str(tree / "dir"), str(tree / "link")]).result["stat"]
    flags = [(e["isreg"], e["isdir"], e["islnk"]) for e in entries]
    assert flags == [(True, False, False), (False, True, False), (False, False, True)]
    followed = run(file_list=[str(tree / "link")], follow=True).result["stat"][0]
    assert (followed["isreg"], followed["islnk"]) == (True, False)
