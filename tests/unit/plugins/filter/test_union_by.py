# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.union_by filter (plugins/filter/union_by.py)

Rule: the defaults keep their order; an entry of ``data`` with the same key replaces
the default completely; entries of ``data`` without a matching default are appended.
Used by bodsch.docker: ``docker_python_packages | bodsch.core.union_by(docker_defaults_python_packages, union_by='name')``.
"""

from __future__ import annotations

import copy

import pytest

from ansible.errors import AnsibleFilterError

from ansible_collections.bodsch.core.plugins.filter.union_by import FilterModule


def union_by(data, defaults, union_by="name"):
    return FilterModule().filters()["union_by"](data, defaults, union_by=union_by)


def test_empty_data_returns_a_copy_of_the_defaults():
    defaults = [{"name": "docker"}]
    result = union_by([], defaults)
    assert result == [{"name": "docker"}]
    result[0]["version"] = "1.0"
    assert defaults == [{"name": "docker"}]


def test_new_entry_is_appended():
    """Used to raise IndexError (found[0] on an empty list)."""
    result = union_by([{"name": "requests"}], [{"name": "docker"}])
    assert result == [{"name": "docker"}, {"name": "requests"}]


def test_defaults_not_listed_in_data_are_kept():
    defaults = [{"name": "docker"}, {"name": "setuptools"}]
    result = union_by([{"name": "requests"}], defaults)
    assert result == [{"name": "docker"}, {"name": "setuptools"}, {"name": "requests"}]


def test_matching_entry_replaces_the_default_in_place():
    defaults = [{"name": "docker", "version": "5.0.0", "compare_direction": "=="}, {"name": "setuptools"}]
    data = [{"name": "docker", "version": "6.0.0"}]
    result = union_by(data, defaults)
    assert result == [{"name": "docker", "version": "6.0.0"}, {"name": "setuptools"}]


def test_entry_without_the_key_is_appended():
    result = union_by([{"version": "1.0"}], [{"name": "docker"}])
    assert result == [{"name": "docker"}, {"version": "1.0"}]


def test_other_key_name():
    defaults = [{"pkg": "a", "v": 1}]
    assert union_by([{"pkg": "a", "v": 2}], defaults, union_by="pkg") == [{"pkg": "a", "v": 2}]


def test_arguments_are_not_mutated():
    data = [{"name": "docker", "version": "6.0.0"}, {"name": "requests"}]
    defaults = [{"name": "docker"}, {"name": "setuptools"}]
    data_before, defaults_before = copy.deepcopy(data), copy.deepcopy(defaults)
    result = union_by(data, defaults)
    assert data == data_before
    assert defaults == defaults_before
    result.append({"name": "x"})
    assert defaults == defaults_before


@pytest.mark.parametrize(
    "data, defaults",
    [
        ("docker", []),
        ([], {"name": "docker"}),
        (["docker"], []),
        ([], ["docker"]),
    ],
)
def test_invalid_input_raises_filter_error(data, defaults):
    with pytest.raises(AnsibleFilterError, match="union_by"):
        union_by(data, defaults)


def test_duplicate_keys_in_data_fail():
    """A second entry with the same key was appended silently next to the replaced default."""
    data = [{"name": "docker", "version": "6.0"}, {"name": "docker", "version": "7.0"}]
    with pytest.raises(AnsibleFilterError, match="docker"):
        union_by(data, [{"name": "docker"}])


def test_entries_without_the_key_may_repeat():
    data = [{"version": "1"}, {"version": "1"}]
    assert union_by(data, []) == data
