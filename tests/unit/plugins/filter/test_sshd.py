# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.merge_lists and sshd_values filters (plugins/filter/sshd.py)

merge_lists is used by the sshd role:
``ssh_defaults_config | bodsch.core.merge_lists(ssh_config)``.
Rule: the user's Host blocks come first (ssh_config uses the first match), followed by
the defaults whose ``host`` the user did not define.
"""

from __future__ import annotations

import copy

import pytest

from ansible.errors import AnsibleFilterError

from ansible_collections.bodsch.core.plugins.filter.sshd import FilterModule


def merge_lists(defaults, data):
    return FilterModule().filters()["merge_lists"](defaults, data)


def sshd_values(data):
    return FilterModule().filters()["sshd_values"](data)


DEFAULTS = (({"host": "*", "SendEnv": ["LANG LC_*"], "hash_known_hosts": False}),)


def defaults():
    """A fresh copy per call: the old filter emptied the list it was given."""
    return [copy.deepcopy(d) for d in DEFAULTS]


def test_user_host_replaces_the_default_and_comes_first():
    data = [{"host": "gitlab", "Port": 2222}, {"host": "*", "hash_known_hosts": True}]
    assert merge_lists(defaults(), data) == [
        {"host": "gitlab", "Port": 2222},
        {"host": "*", "hash_known_hosts": True},
    ]


def test_defaults_not_defined_by_the_user_are_appended():
    data = [{"host": "gitlab", "Port": 2222}]
    assert merge_lists(defaults(), data) == [{"host": "gitlab", "Port": 2222}] + defaults()


def test_defaults_are_not_mutated():
    """Used to delete the replaced entry from the caller's defaults list."""
    given = defaults()
    merge_lists(given, [{"host": "*", "hash_known_hosts": True}])
    assert given == defaults()


def test_result_is_a_new_list():
    given = defaults()
    data = [{"host": "gitlab"}]
    for d, u in ((given, []), ([], data), (given, data)):
        result = merge_lists(d, u)
        result.append({"host": "x"})
    assert given == defaults()
    assert data == [{"host": "gitlab"}]


@pytest.mark.parametrize("empty", [[], {}, None])
def test_empty_user_input_returns_the_defaults(empty):
    """The sshd role's default is ``ssh_config: {}``."""
    assert merge_lists(defaults(), empty) == defaults()


@pytest.mark.parametrize(
    "defaults, data",
    [
        (list(DEFAULTS), [{"Port": 22}]),  # no host
        (list(DEFAULTS), ["gitlab"]),
        (list(DEFAULTS), {"host": "gitlab"}),
        ("x", []),
    ],
)
def test_invalid_input_raises_filter_error(defaults, data):
    with pytest.raises(AnsibleFilterError, match="merge_lists"):
        merge_lists(defaults, data)


def test_sshd_values_maps_known_keys_recursively():
    data = {"password_authentication": False, "match_users": [{"username": "x", "options": {"x11_forwarding": False}}]}
    assert sshd_values(data) == {
        "PasswordAuthentication": False,
        "Match": [{"username": "x", "options": {"X11Forwarding": False}}],
    }


def test_sshd_values_keeps_unknown_keys():
    assert sshd_values({"ForceCommand": "internal-sftp"}) == {"ForceCommand": "internal-sftp"}
