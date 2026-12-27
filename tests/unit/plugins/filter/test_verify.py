# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.compare_list and bodsch.core.upgrade (plugins/filter/verify.py)

upgrade is used by bodsch.scm (forgejo) with two registered stat results:
``stat_forgejo_path | bodsch.core.upgrade(stat_old_forgejo_path)``. Both stat tasks run
with ``ignore_errors: true``, so a result may come without a ``stat`` key.
"""

from __future__ import annotations

import pytest

from ansible_collections.bodsch.core.plugins.filter.verify import FilterModule

FILTERS = FilterModule().filters()


def upgrade(install_path, bin_path):
    return FILTERS["upgrade"](install_path, bin_path)


def stat(**kwargs):
    return {"stat": dict(kwargs)}


MISSING = stat(exists=False)
DIRECTORY = stat(exists=True, isdir=True, islnk=False)
BINARY = stat(exists=True, isdir=False, islnk=False)
SYMLINK = stat(exists=True, isdir=False, islnk=True)


def test_compare_list_keeps_order_of_the_first_list():
    assert FILTERS["compare_list"](["c", "a", "b"], ["a", "c"]) == ["c", "a"]
    assert FILTERS["compare_list"](["a"], []) == []


@pytest.mark.parametrize(
    "install_path, bin_path, expected",
    [
        (MISSING, BINARY, True),  # old plain binary -> upgrade
        (DIRECTORY, BINARY, True),
        (DIRECTORY, SYMLINK, False),  # already managed by a symlink
        (MISSING, SYMLINK, False),
        (DIRECTORY, MISSING, False),
        (MISSING, MISSING, False),
    ],
)
def test_upgrade(install_path, bin_path, expected):
    assert upgrade(install_path, bin_path) is expected


@pytest.mark.parametrize(
    "failed",
    [{"failed": True, "msg": "permission denied"}, {"skipped": True}],
)
def test_upgrade_with_a_failed_stat_counts_as_missing(failed):
    """A failed or skipped stat has no 'stat' key; it used to raise AttributeError."""
    assert upgrade(failed, BINARY) is True
    assert upgrade(DIRECTORY, failed) is False


@pytest.mark.parametrize("bin_stat, expected", [
    ({"stat": {"exists": True, "islnk": False}}, True),
    ({"stat": {"exists": True, "islnk": True}}, False),
    ({"stat": {"exists": False}}, False),
    ({"skipped": True}, False),
])
def test_upgrade_with_only_the_binary(bin_stat, expected):
    """The piped install_path result had no effect; the binary result alone is enough now."""
    assert FILTERS["upgrade"](bin_stat) is expected
