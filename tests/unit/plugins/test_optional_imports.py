# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""Every plugin must import when its optional third-party libraries are missing.

A managed node rarely has jinja2, cryptography, dnspython, dirsync or a MySQL driver.
A module that imports them unguarded dies with a traceback before it can tell the
user what to install. The expected pattern is::

    try:
        import dirsync
    except ImportError:
        HAS_DIRSYNC = False
        DIRSYNC_IMPORT_ERROR = traceback.format_exc()
    else:
        HAS_DIRSYNC = True

and ``module.fail_json(msg=missing_required_lib("dirsync"), exception=...)`` only
where the feature that needs it is used.
"""

from __future__ import annotations

import importlib

import pytest

from ansible_collections.bodsch.core.tests.unit.helpers import (
    blocked_imports,
    import_name,
    python_files,
)

# Not part of a minimal Python on the managed node.
TARGET_OPTIONAL_LIBS = (
    "apt", "apt_pkg", "bcrypt", "cryptography", "dirsync", "dns",
    "jinja2", "MySQLdb", "passlib", "pymysql",
)
# On the controller, jinja2 and cryptography come with ansible-core itself.
CONTROLLER_OPTIONAL_LIBS = tuple(
    lib for lib in TARGET_OPTIONAL_LIBS if lib not in ("jinja2", "cryptography")
)

# relpath -> reason. xfail(strict=True): remove the entry once the plugin is fixed.
KNOWN_ISSUES = {
}

TARGET_FILES = python_files("modules") + python_files("module_utils")
CONTROLLER_FILES = python_files("filter") + python_files("lookup") + python_files("action")


def _params(files):
    for relpath in files:
        reason = KNOWN_ISSUES.get(relpath)
        marks = [pytest.mark.xfail(reason=reason, strict=True)] if reason else []
        yield pytest.param(relpath, id=relpath, marks=marks)


@pytest.mark.parametrize("relpath", list(_params(TARGET_FILES)))
def test_target_plugin_imports_without_optional_libraries(relpath):
    with blocked_imports(TARGET_OPTIONAL_LIBS):
        importlib.import_module(import_name(relpath))


@pytest.mark.parametrize("relpath", list(_params(CONTROLLER_FILES)))
def test_controller_plugin_imports_without_optional_libraries(relpath):
    with blocked_imports(CONTROLLER_OPTIONAL_LIBS):
        importlib.import_module(import_name(relpath))
