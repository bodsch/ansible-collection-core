# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""Every lookup plugin loads and provides a LookupModule with valid documentation."""

from __future__ import annotations

import importlib

import pytest

from ansible.plugins.lookup import LookupBase

from ansible_collections.bodsch.core.tests.unit.helpers import (
    doc_yaml,
    import_name,
    python_files,
)

LOOKUP_FILES = python_files("lookup")

# relpath -> reason. xfail(strict=True): remove the entry once fixed.
KNOWN_ISSUES = {
    "plugins/lookup/file_glob.py": "DOCUMENTATION.name is 'fileglob' (the builtin's name), not 'file_glob'",
}


def _params():
    for relpath in LOOKUP_FILES:
        reason = KNOWN_ISSUES.get(relpath)
        marks = [pytest.mark.xfail(reason=reason, strict=True)] if reason else []
        yield pytest.param(relpath, id=relpath, marks=marks)


@pytest.mark.parametrize("relpath", LOOKUP_FILES)
def test_lookup_module_class(relpath):
    module = importlib.import_module(import_name(relpath))
    assert issubclass(module.LookupModule, LookupBase)


@pytest.mark.parametrize("relpath", list(_params()))
def test_lookup_documentation(relpath):
    doc = doc_yaml(relpath)["DOCUMENTATION"]
    assert isinstance(doc, dict), "DOCUMENTATION missing or not a mapping"
    name = relpath.rsplit("/", 1)[-1][:-3]
    documented = doc.get("name", doc.get("lookup"))  # "lookup:" is the older spelling, still accepted
    assert documented == name, f"DOCUMENTATION.name is {documented!r}, expected {name!r}"
