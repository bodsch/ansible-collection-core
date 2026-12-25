# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.python_extra_args filter (plugins/filter/python.py)

Used by bodsch.docker, bodsch.cloud and ansible-kimai as
``<role>_python_extra_args | default([]) | bodsch.core.python_extra_args(python_version=...)``,
so the piped list carries the user's arguments.
"""

from __future__ import annotations

import pytest

from ansible.errors import AnsibleFilterError

from ansible_collections.bodsch.core.plugins.filter.python import FilterModule

PY310 = {"major": 3, "minor": 10}
PY313 = {"major": 3, "minor": 13}


def extra_args(data, python_version, **kwargs):
    return FilterModule().filters()["python_extra_args"](data, python_version, **kwargs)


def test_piped_arguments_are_kept():
    """The piped list used to be ignored completely."""
    assert extra_args(["--no-cache-dir"], PY310) == "--no-cache-dir"


def test_break_system_packages_from_python_3_11():
    assert extra_args([], PY313) == "--break-system-packages"
    assert extra_args([], {"major": "3", "minor": "11"}) == "--break-system-packages"


def test_no_break_system_packages_below_3_11_or_when_disabled():
    assert extra_args([], PY310) == ""
    assert extra_args([], PY313, break_system_packages=False) == ""


def test_order_is_kept_and_duplicates_removed():
    """Order used to depend on set() iteration, i.e. on the hash seed."""
    result = extra_args(
        ["--user", "--no-cache-dir", "--user"], PY313, extra_args=["--pre", "--no-cache-dir"]
    )
    assert result == "--user --no-cache-dir --pre --break-system-packages"


def test_break_system_packages_is_not_doubled():
    assert extra_args(["--break-system-packages"], PY313) == "--break-system-packages"


@pytest.mark.parametrize("empty", [None, []])
def test_empty_input(empty):
    assert extra_args(empty, PY310) == ""


def test_arguments_are_not_mutated():
    data, more = ["--user"], ["--pre"]
    extra_args(data, PY313, extra_args=more)
    assert data == ["--user"]
    assert more == ["--pre"]


@pytest.mark.parametrize("bad", ["--user", {"a": 1}, 3])
def test_invalid_input_is_reported(bad):
    with pytest.raises(AnsibleFilterError, match="python_extra_args"):
        extra_args(bad, PY310)
