# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""Every filter has documentation for ansible-doc, and it matches the filter's signature.

The documentation is either a sidecar file plugins/filter/<name>.yml or a DOCUMENTATION
string in the filter's Python file (C(name) or C(module) equal to the filter name).
C(_input) is the piped value (the first argument); every other parameter of the filter
function must be documented as an option, and an option is C(required) exactly when the
parameter has no default.
"""

from __future__ import annotations

import ast
import importlib
import inspect
import os

import pytest
import yaml

from ansible_collections.bodsch.core.tests.unit.helpers import (
    COLLECTION_ROOT,
    import_name,
    plugin_files,
    python_files,
)


def _filters():
    """(filter name, function, python relpath) for every exported filter."""
    for relpath in python_files("filter"):
        module = importlib.import_module(import_name(relpath))
        for name, func in module.FilterModule().filters().items():
            yield name, func, relpath


def _sidecar_docs():
    docs = {}
    for relpath in plugin_files("filter", (".yml", ".yaml")):
        with open(os.path.join(COLLECTION_ROOT, relpath), encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        doc = data.get("DOCUMENTATION") or {}
        if doc.get("name"):
            docs[doc["name"]] = doc
    return docs


def _inline_docs(relpath):
    """DOCUMENTATION strings in a filter's Python file, by documented name."""
    with open(os.path.join(COLLECTION_ROOT, relpath), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    docs = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "DOCUMENTATION" for t in node.targets):
            doc = yaml.safe_load(ast.literal_eval(node.value)) or {}
            docs[doc.get("name") or doc.get("module")] = doc
    return docs


SIDECAR = _sidecar_docs()
FILTERS = sorted(_filters())


def _doc_for(name, relpath):
    return SIDECAR.get(name) or _inline_docs(relpath).get(name)


@pytest.mark.parametrize("name, func, relpath", FILTERS, ids=[f[0] for f in FILTERS])
def test_filter_is_documented(name, func, relpath):
    doc = _doc_for(name, relpath)
    assert doc, f"filter {name!r} ({relpath}) has no documentation: add plugins/filter/{name}.yml"
    assert doc.get("short_description"), f"{name}: short_description missing"


@pytest.mark.parametrize("name, func, relpath", FILTERS, ids=[f[0] for f in FILTERS])
def test_documented_options_match_the_signature(name, func, relpath):
    doc = _doc_for(name, relpath)
    if not doc:
        pytest.skip("not documented (reported by test_filter_is_documented)")
    options = dict(doc.get("options") or {})
    if not options:
        pytest.skip("documentation without options (older inline style)")

    params = list(inspect.signature(func).parameters.values())[1:]  # first one is the piped value
    params = [p for p in params if p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)]
    options.pop("_input", None)

    assert set(options) == {p.name for p in params}, (
        f"{name}: documented options {sorted(options)} != parameters {[p.name for p in params]}")
    for param in params:
        required = param.default is inspect.Parameter.empty
        assert bool(options[param.name].get("required", False)) == required, (
            f"{name}: option {param.name!r} required={not required} in the docs, but the parameter "
            f"{'has no' if required else 'has a'} default")
