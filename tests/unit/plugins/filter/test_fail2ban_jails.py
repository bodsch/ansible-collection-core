# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.f2b_merge_jails filter (plugins/filter/fail2ban_jails.py)

Used by roles/fail2ban: ``fail2ban_defaults_jails | bodsch.core.f2b_merge_jails(fail2ban_jails)``.
"""

from __future__ import annotations

import copy

import pytest

from ansible.errors import AnsibleFilterError

from ansible_collections.bodsch.core.plugins.filter.fail2ban_jails import FilterModule


def merge(defaults, data):
    return FilterModule().filters()["f2b_merge_jails"](defaults, data)


DEFAULTS = [
    {"name": "ssh", "enabled": False, "port": "ssh", "filter": "sshd"},
    {"name": "ssh-ddos", "enabled": False, "filter": "sshd-ddos"},
]


def test_matching_jail_is_merged_shallow_user_wins():
    result = merge(DEFAULTS, [{"name": "ssh", "enabled": True, "maxretry": 2}])
    assert result == [
        {"name": "ssh", "enabled": True, "port": "ssh", "filter": "sshd", "maxretry": 2},
        {"name": "ssh-ddos", "enabled": False, "filter": "sshd-ddos"},
    ]


def test_nested_values_are_replaced_not_merged():
    result = merge([{"name": "a", "opts": {"x": 1, "y": 2}}], [{"name": "a", "opts": {"x": 9}}])
    assert result == [{"name": "a", "opts": {"x": 9}}]


def test_new_jails_are_added_and_result_is_sorted_by_name():
    result = merge(DEFAULTS, [{"name": "nginx", "enabled": True}, {"name": "apache"}])
    assert [j["name"] for j in result] == ["apache", "nginx", "ssh", "ssh-ddos"]


@pytest.mark.parametrize("empty", [None, []])
def test_one_side_empty(empty):
    assert merge(DEFAULTS, empty) == DEFAULTS
    assert [j["name"] for j in merge(empty, list(reversed(DEFAULTS)))] == ["ssh", "ssh-ddos"]


def test_duplicate_names_in_data_each_merge_with_the_first_default():
    defaults = [{"name": "a", "v": 1, "d": 1}, {"name": "a", "v": 2}]
    result = merge(defaults, [{"name": "a", "v": 10}, {"name": "a", "v": 20}])
    assert result == [{"name": "a", "v": 10, "d": 1}, {"name": "a", "v": 20, "d": 1}]


def test_inputs_are_not_changed_and_results_are_copies():
    defaults, data = copy.deepcopy(DEFAULTS), [{"name": "ssh", "opts": {"x": 1}}]
    before = (copy.deepcopy(defaults), copy.deepcopy(data))

    result = merge(defaults, data)
    result[0]["opts"]["x"] = 99
    result[1]["enabled"] = True

    assert (defaults, data) == before


@pytest.mark.parametrize(
    "defaults, data, match",
    [
        ("ssh", [], "defaults must be a list"),
        ([], [{"enabled": True}], r"data\[0\] is missing the required 'name' key"),
        ([], ["ssh"], r"data\[0\] must be a dictionary"),
    ],
)
def test_invalid_input(defaults, data, match):
    with pytest.raises(AnsibleFilterError, match=match):
        merge(defaults, data)
