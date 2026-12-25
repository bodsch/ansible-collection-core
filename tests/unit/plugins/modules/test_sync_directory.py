# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.sync_directory"""

from __future__ import annotations

import importlib

import pytest

from ansible_collections.bodsch.core.tests.unit.helpers import (
    blocked_imports,
    run_module_main,
)

MODULE = "ansible_collections.bodsch.core.plugins.modules.sync_directory"


@pytest.mark.parametrize("check_mode", [False, True])
def test_missing_dirsync_fails_with_install_hint(tmp_path, check_mode):
    """Without dirsync on the target the module must say so, not die with a traceback.

    Check mode fails too: a real run could not succeed, so predicting "ok" would lie.
    """
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    dst.mkdir()

    with blocked_imports(("dirsync",)):
        module = importlib.import_module(MODULE)
        result = run_module_main(module, {
            "source_directory": str(src),
            "destination_directory": str(dst),
            "_ansible_check_mode": check_mode,
        })

    assert result.failed
    assert "dirsync" in result.result["msg"]
    assert "Failed to import the required Python library" in result.result["msg"]
    assert result.result.get("exception"), "the original ImportError should be passed on"
    assert not any(dst.iterdir()), "nothing may be written"
