# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""Shebangs of the plugins.

Modules: none, or exactly ``#!/usr/bin/python``. Ansible only applies interpreter
discovery and ``ansible_python_interpreter`` to that one; ``#!/usr/bin/python3`` is
left as it is (only an ``ansible_python3_interpreter`` variable would change it), so a
module with it runs on the system Python even when the inventory points to a venv.

Everything else (module_utils, filters, lookups, actions) is imported, never executed:
no shebang. Same rules as ``ansible-test sanity --test shebang``.
"""

from __future__ import annotations

import os

import pytest

from ansible_collections.bodsch.core.tests.unit.helpers import (
    COLLECTION_ROOT,
    python_files,
)

MODULE_SHEBANG = b"#!/usr/bin/python"

MODULES = python_files("modules")
OTHERS = (python_files("module_utils") + python_files("filter")
          + python_files("lookup") + python_files("action"))


def _first_line(relpath):
    with open(os.path.join(COLLECTION_ROOT, relpath), "rb") as fh:
        return fh.readline().strip()


@pytest.mark.parametrize("relpath", MODULES)
def test_module_shebang(relpath):
    line = _first_line(relpath)
    if line.startswith(b"#!"):
        assert line == MODULE_SHEBANG, f"expected {MODULE_SHEBANG!r} or none, found {line!r}"


@pytest.mark.parametrize("relpath", OTHERS)
def test_non_module_has_no_shebang(relpath):
    line = _first_line(relpath)
    assert not line.startswith(b"#!"), f"imported plugin file must not have a shebang, found {line!r}"


@pytest.mark.parametrize("relpath", MODULES + OTHERS)
def test_plugin_not_executable(relpath):
    mode = os.stat(os.path.join(COLLECTION_ROOT, relpath)).st_mode
    assert not mode & 0o111, f"{relpath} must not be executable (mode {oct(mode & 0o777)})"
