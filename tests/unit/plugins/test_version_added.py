# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""version_added must be a major or minor release (X.Y.0), as ansible-test sanity requires.

Checked for the plugin itself and for every option and suboption.
"""

from __future__ import annotations

import re

import pytest

from ansible_collections.bodsch.core.tests.unit.helpers import doc_yaml, python_files

FILES = python_files("modules") + python_files("lookup")
MAJOR_OR_MINOR = re.compile(r"^\d+\.\d+\.0$")


def _version_added(doc, where="DOCUMENTATION"):
    """Yield (location, value) for every version_added in a DOCUMENTATION mapping."""
    if "version_added" in doc:
        yield where, str(doc["version_added"])
    for key in ("options", "suboptions"):
        for name, option in (doc.get(key) or {}).items():
            if isinstance(option, dict):
                yield from _version_added(option, f"{where}.{key}.{name}")


@pytest.mark.parametrize("relpath", FILES)
def test_version_added_is_major_or_minor(relpath):
    doc = doc_yaml(relpath)["DOCUMENTATION"]
    if not isinstance(doc, dict):
        pytest.skip("no DOCUMENTATION (covered by the docs contract test)")
    wrong = [f"{where}: {value!r}" for where, value in _version_added(doc) if not MAJOR_OR_MINOR.match(value)]
    assert not wrong, "version_added must be X.Y.0:\n" + "\n".join(wrong)
