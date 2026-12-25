# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.directories: path expansion through the real AnsibleModule.

``~`` and environment variables in base_path and paths[].path are expanded (used e.g.
with ``base_path: ~/.config/pipewire`` under become_user). Real directories in a temp
HOME; nothing is faked.
"""

from __future__ import annotations

import importlib

import pytest

from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main

MODULE = "ansible_collections.bodsch.core.plugins.modules.directories"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("APP_DIR", str(tmp_path / "app"))
    return tmp_path


@pytest.mark.parametrize(
    "base_path, path, expected",
    [
        ("~/.config/pipewire", "client.conf.d", ".config/pipewire/client.conf.d"),
        ("$HOME/srv", "data/cache", "srv/data/cache"),
        ("${APP_DIR}", "logs", "app/logs"),
        ("/", "~/abs", "abs"),
        ("/", "$APP_DIR/abs", "app/abs"),
    ],
)
def test_tilde_and_variables_are_expanded(home, base_path, path, expected):
    module = importlib.import_module(MODULE)

    result = run_module_main(module, {"base_path": base_path, "paths": [{"path": path}], "mode": "0750"})

    assert not result.failed, result.result
    assert result.result["changed"] is True
    assert (home / expected).is_dir()
    assert result.result["directories"][0]["path"] == str(home / expected)


def test_second_run_is_unchanged(home):
    module = importlib.import_module(MODULE)
    args = {"base_path": "~/srv", "paths": [{"path": "data"}], "mode": "0750"}

    run_module_main(module, args)
    result = run_module_main(module, args)

    assert result.result["changed"] is False
