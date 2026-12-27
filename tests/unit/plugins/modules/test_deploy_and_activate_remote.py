# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.deploy_and_activate_remote through main() (argspec and wiring).

The deployment logic itself is covered in module_utils/test_versioned_deployment.py.
"""

from __future__ import annotations

import importlib
import os
import stat

from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main

MODULE = "ansible_collections.bodsch.core.plugins.modules.deploy_and_activate_remote"


def run(tmp_path, **args):
    src = tmp_path / "src"
    if not src.exists():
        src.mkdir()
        (src / "tool").write_text("#!/bin/sh\necho 1.0\n")
    (tmp_path / "bin").mkdir(exist_ok=True)
    values = dict(
        install_dir=str(tmp_path / "opt" / "1.0"), link_dir=str(tmp_path / "bin"),
        src_dir=str(src), items=[{"name": "tool"}], mode="0750",
    )
    values.update(args)
    return run_module_main(importlib.import_module(MODULE), values)


def test_deploy_then_unchanged(tmp_path):
    first = run(tmp_path)
    second = run(tmp_path)

    assert not first.failed, first.result.get("msg")
    assert first.result["changed"] is True and first.result["activated"] is True
    assert second.result["changed"] is False
    binary = tmp_path / "opt" / "1.0" / "tool"
    assert stat.S_IMODE(os.stat(binary).st_mode) == 0o750
    assert os.readlink(tmp_path / "bin" / "tool") == str(binary)


def test_check_mode_returns_plan(tmp_path):
    result = run(tmp_path, _ansible_check_mode=True)
    assert not result.failed, result.result.get("msg")
    assert result.result["changed"] is True
    assert result.result["plan"]["tool"]["copy"] is True
    assert not os.path.exists(tmp_path / "opt")


def test_items_are_required(tmp_path):
    result = run_module_main(importlib.import_module(MODULE), {"install_dir": str(tmp_path)})
    assert result.failed and "items" in result.result["msg"]


def test_unquoted_yaml_mode(tmp_path):
    """`mode: 0640` reaches the module as int 416; as type str it became "416" and then 0o416."""
    result = run(tmp_path, mode=0o640)
    assert not result.failed, result.result.get("msg")
    assert stat.S_IMODE(os.stat(tmp_path / "opt" / "1.0" / "tool").st_mode) == 0o640
