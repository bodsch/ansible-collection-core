# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""All plugins must run on the oldest supported Python.

Managed nodes: Debian 12 / Ubuntu 22.04, so Python 3.10 (see helpers.MIN_TARGET_PYTHON).
Controller: ansible-core >= 2.17, so Python 3.10 as well.

Two checks, because tests usually run on a much newer interpreter:
1. the syntax must parse with ast's feature_version set to the minimum
   (catches e.g. PEP 695 ``type X = ...``, ``except*``, generic class syntax);
2. no stdlib name that was added after the minimum may be used.
"""

from __future__ import annotations

import ast

import pytest

from ansible_collections.bodsch.core.tests.unit.helpers import (
    MIN_CONTROLLER_PYTHON,
    MIN_TARGET_PYTHON,
    python_files,
    read_source,
)

TARGET_FILES = python_files("modules") + python_files("module_utils")
CONTROLLER_FILES = python_files("filter") + python_files("lookup") + python_files("action")

# module -> {name: python version that added it}. Only what is plausible in this code base.
NEWER_STDLIB = {
    "tomllib": {"*": (3, 11)},
    "datetime": {"UTC": (3, 11)},
    "enum": {"StrEnum": (3, 11), "verify": (3, 11), "ReprEnum": (3, 11)},
    "typing": {
        "Self": (3, 11), "LiteralString": (3, 11), "Never": (3, 11), "assert_never": (3, 11),
        "reveal_type": (3, 11), "Required": (3, 11), "NotRequired": (3, 11),
        "TypeVarTuple": (3, 11), "Unpack": (3, 11), "dataclass_transform": (3, 11),
        "override": (3, 12), "TypeAliasType": (3, 12), "ReadOnly": (3, 13), "TypeIs": (3, 13),
    },
    "itertools": {"batched": (3, 12)},
    "hashlib": {"file_digest": (3, 11)},
    "asyncio": {"TaskGroup": (3, 11), "timeout": (3, 11)},
    "contextlib": {"chdir": (3, 11)},
    "operator": {"call": (3, 11)},
    "warnings": {"deprecated": (3, 13)},
    "copy": {"replace": (3, 13)},
}
NEWER_BUILTINS = {"ExceptionGroup": (3, 11), "BaseExceptionGroup": (3, 11)}


def _newer_names(tree, minimum):
    """Yield (lineno, text) for uses of stdlib names newer than `minimum`."""
    aliases = {}  # local name -> stdlib module
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top in NEWER_STDLIB:
                    aliases[alias.asname or top] = top
                    added = NEWER_STDLIB[top].get("*")
                    if added and added > minimum:
                        yield node.lineno, f"import {alias.name} (Python {added[0]}.{added[1]})"
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            top = node.module.split(".")[0]
            table = NEWER_STDLIB.get(top, {})
            for alias in node.names:
                added = table.get(alias.name) or table.get("*")
                if added and added > minimum:
                    yield node.lineno, f"from {node.module} import {alias.name} (Python {added[0]}.{added[1]})"

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            module = aliases.get(node.value.id)
            added = NEWER_STDLIB.get(module, {}).get(node.attr) if module else None
            if added and added > minimum:
                yield node.lineno, f"{node.value.id}.{node.attr} (Python {added[0]}.{added[1]})"
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            added = NEWER_BUILTINS.get(node.id)
            if added and added > minimum:
                yield node.lineno, f"{node.id} (Python {added[0]}.{added[1]})"
        elif isinstance(node, getattr(ast, "TryStar", ())):
            yield node.lineno, "except* (Python 3.11)"


def _check(relpath, minimum, source=None):
    if source is None:
        source = read_source(relpath)
    ast.parse(source, filename=relpath, feature_version=minimum)  # SyntaxError fails the test
    problems = [f"{relpath}:{line}: {text}" for line, text in _newer_names(ast.parse(source), minimum)]
    assert not problems, "\n".join(sorted(set(problems)))


@pytest.mark.parametrize("relpath", TARGET_FILES)
def test_target_side_runs_on_min_python(relpath):
    _check(relpath, MIN_TARGET_PYTHON)


@pytest.mark.parametrize("relpath", CONTROLLER_FILES)
def test_controller_side_runs_on_min_python(relpath):
    _check(relpath, MIN_CONTROLLER_PYTHON)


@pytest.mark.parametrize("snippet", [
    "type Alias = int\n",
    "def f[T](x: T) -> T:\n    return x\n",
    "try:\n    pass\nexcept* ValueError:\n    pass\n",
    "import tomllib\n",
    "from typing import Self\n",
    "import datetime\nx = datetime.UTC\n",
    "raise ExceptionGroup('x', [])\n",
])
def test_checker_rejects_newer_code(snippet):
    """Guard for the guard: the check must actually reject code newer than 3.10."""
    with pytest.raises((SyntaxError, AssertionError)):
        _check("snippet.py", (3, 10), source=snippet)


def test_checker_accepts_310_code():
    _check("snippet.py", (3, 10), source="from typing import Optional\nx: int | None = None\nmatch x:\n    case _:\n        pass\n")
