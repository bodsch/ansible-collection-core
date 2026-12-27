# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""Filters that had no behaviour test: each documented rule of their ansible-doc page.

- remove_empty_values (clean_dictionary.py)
- persistent_pool, clients_type (openvpn_persistent_pool.py)
"""

from __future__ import annotations

import copy

import pytest

from ansible_collections.bodsch.core.plugins.filter.clean_dictionary import FilterModule as Clean
from ansible_collections.bodsch.core.plugins.filter.openvpn_persistent_pool import FilterModule as Pool

remove_empty_values = Clean().filters()["remove_empty_values"]
persistent_pool = Pool().filters()["persistent_pool"]
clients_type = Pool().filters()["clients_type"]


# --- remove_empty_values ------------------------------------------------------------

def test_empty_values_are_removed_and_false_and_zero_kept():
    """A config renderer relies on this: dropping `tls: false` or `port: 0` would switch
    a setting back to the program's default instead of turning it off."""
    data = {"name": "web", "port": 0, "ratio": 0.0, "tls": False, "comment": "", "aliases": [], "options": {}, "x": None}
    assert remove_empty_values(data) == {"name": "web", "port": 0, "ratio": 0.0, "tls": False}


def test_nested_structures_are_cleaned():
    data = {"a": [1, None, "", {"b": "", "c": 2}], "d": {"e": None, "f": [False, []]}}
    assert remove_empty_values(data) == {"a": [1, {"c": 2}], "d": {"f": [False]}}


def test_values_that_become_empty_are_kept():
    """Documented: the emptiness check runs before the content is cleaned."""
    assert remove_empty_values({"a": {"b": None}, "c": [None]}) == {"a": {}, "c": []}


@pytest.mark.parametrize("value", ["text", 5, True, None])
def test_other_types_are_returned_unchanged(value):
    assert remove_empty_values(value) == value


def test_input_is_not_changed():
    data = {"a": {"b": None, "c": 1}}
    before = copy.deepcopy(data)
    remove_empty_values(data)
    assert data == before


# --- persistent_pool / clients_type ---------------------------------------------------

CLIENTS = [
    {"name": "alice", "static_ip": "10.8.3.10"},
    {"name": "bob"},
    {"name": "carol", "static_ip": "10.8.3.12", "state": "absent", "roadrunner": True},
    {"name": "dave", "roadrunner": False},
]


def test_persistent_pool_selects_clients_with_a_static_ip():
    """state defaults to present; a client marked absent must stay absent, or its
    reserved address would be handed out again while the old client still uses it."""
    assert persistent_pool(CLIENTS) == [
        {"name": "alice", "state": "present", "static_ip": "10.8.3.10"},
        {"name": "carol", "state": "absent", "static_ip": "10.8.3.12"},
    ]


def test_clients_type_static_and_roadrunner():
    assert [c["name"] for c in clients_type(CLIENTS)] == ["alice", "bob", "dave"]
    assert [c["name"] for c in clients_type(CLIENTS, "roadrunner")] == ["carol"]


def test_clients_type_unknown_type_returns_nothing():
    assert clients_type(CLIENTS, "mobile") == []
