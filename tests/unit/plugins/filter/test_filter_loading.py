# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""Every filter file loads, exports callables, and no filter name is defined twice.

Also checks the filter documentation files (plugins/filter/<name>.yml) that
ansible-doc reads: YAML with a DOCUMENTATION mapping whose name is a filter that exists.
"""

from __future__ import annotations

import collections
import importlib
import os

import pytest
import yaml

from ansible_collections.bodsch.core.tests.unit.helpers import (
    COLLECTION_ROOT,
    import_name,
    plugin_files,
    python_files,
)

FILTER_FILES = python_files("filter")
DOC_FILES = plugin_files("filter", (".yml", ".yaml"))

# repo-relative path -> reason. xfail(strict=True): remove the entry once fixed.
KNOWN_DOC_ISSUES = {
}


def _exported(relpath):
    module = importlib.import_module(import_name(relpath))
    return module.FilterModule().filters()


@pytest.mark.parametrize("relpath", FILTER_FILES)
def test_filter_module_exports_callables(relpath):
    filters = _exported(relpath)
    assert isinstance(filters, dict) and filters, "filters() must return a non-empty dict"
    for name, func in filters.items():
        assert callable(func), f"{name} is not callable"


def test_filter_names_are_unique():
    owners = collections.defaultdict(list)
    for relpath in FILTER_FILES:
        try:
            names = _exported(relpath)
        except ImportError:
            continue  # reported by test_optional_imports
        for name in names:
            owners[name].append(relpath)
    duplicates = {name: files for name, files in owners.items() if len(files) > 1}
    assert not duplicates, f"filters defined more than once (last loaded wins): {duplicates}"


def _doc_params():
    for relpath in DOC_FILES:
        reason = KNOWN_DOC_ISSUES.get(relpath)
        marks = [pytest.mark.xfail(reason=reason, strict=True)] if reason else []
        yield pytest.param(relpath, id=relpath, marks=marks)


@pytest.mark.parametrize("relpath", list(_doc_params()))
def test_filter_doc_file(relpath):
    path = os.path.join(COLLECTION_ROOT, relpath)
    filename = os.path.basename(relpath)
    if os.path.getsize(path) == 0:
        pytest.skip("empty stub, not written yet")

    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    assert isinstance(data, dict) and isinstance(data.get("DOCUMENTATION"), dict), (
        "expected a YAML mapping with a DOCUMENTATION mapping")

    stem = os.path.splitext(filename)[0]
    doc = data["DOCUMENTATION"]
    assert doc.get("name") == stem, f"DOCUMENTATION.name is {doc.get('name')!r}, expected {stem!r}"

    exported = set()
    for relpath in FILTER_FILES:
        try:
            exported.update(_exported(relpath))
        except ImportError:
            pass
    assert stem in exported, f"no filter named {stem!r} is exported by plugins/filter/*.py"
