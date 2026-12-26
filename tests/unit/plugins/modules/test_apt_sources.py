# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.apt_sources, run end to end through main() with a repo file in a temp dir.

Key handling is covered in module_utils/test_deb822_repo.py; here only the module layer.
"""

from __future__ import annotations

import importlib
import os

from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main

MODULE = "ansible_collections.bodsch.core.plugins.modules.apt_sources"

EXPECTED = "Types: deb\nURIs: https://repo.example.com/debian\nSuites: bookworm\nComponents: main\nEnabled: yes\n"


def run(tmp_path, **args):
    values = dict(
        name="example", dest=str(tmp_path / "example.sources"),
        uris=["https://repo.example.com/debian"], suites=["bookworm"], components=["main"],
    )
    values.update(args)
    return run_module_main(importlib.import_module(MODULE), values)


def test_without_key_option(tmp_path):
    """`key` is optional; leaving it out used to crash with AttributeError on None.get()."""
    first = run(tmp_path)
    second = run(tmp_path)

    assert not first.failed, first.result.get("msg")
    assert first.result["changed"] is True and second.result["changed"] is False
    assert (tmp_path / "example.sources").read_text() == EXPECTED
    assert first.result["key_path"] is None


def test_signed_by_is_written(tmp_path):
    result = run(tmp_path, signed_by="/usr/share/keyrings/example.gpg", key={"method": "none"})
    assert not result.failed
    assert "Signed-By: /usr/share/keyrings/example.gpg\n" in (tmp_path / "example.sources").read_text()
    assert result.result["key_path"] == "/usr/share/keyrings/example.gpg"


def test_check_mode_predicts_without_writing(tmp_path):
    result = run(tmp_path, _ansible_check_mode=True)
    assert not result.failed
    assert result.result["changed"] is True
    assert not os.path.exists(tmp_path / "example.sources")


def test_absent(tmp_path):
    run(tmp_path)
    first = run(tmp_path, state="absent")
    second = run(tmp_path, state="absent")

    assert not first.failed, first.result.get("msg")
    assert first.result["changed"] is True and second.result["changed"] is False
    assert not os.path.exists(tmp_path / "example.sources")


def test_absent_check_mode_keeps_file(tmp_path):
    run(tmp_path)
    result = run(tmp_path, state="absent", _ansible_check_mode=True)
    assert result.result["changed"] is True
    assert os.path.exists(tmp_path / "example.sources")


def test_invalid_filename_fails(tmp_path):
    result = run(tmp_path, dest=None, filename="example.list")
    assert result.failed and "must end with .sources" in result.result["msg"]


def test_invalid_spec_fails_before_the_key_is_fetched(tmp_path, monkeypatch):
    """A ValueError from the spec used to end in a traceback, after the key was already installed."""
    from ansible_collections.bodsch.core.plugins.module_utils import deb822_repo

    def no_download(*args, **kwargs):
        raise AssertionError("key fetched before the spec was validated")

    monkeypatch.setattr(deb822_repo, "fetch_url", no_download)
    result = run(tmp_path, components=[], key={"method": "download", "url": "https://x/key", "dest": str(tmp_path / "k.gpg")})
    assert result.failed and "at least one 'component'" in result.result["msg"]
