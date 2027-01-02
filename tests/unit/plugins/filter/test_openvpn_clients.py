# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.openvpn_clients filter (plugins/filter/openvpn.py)

Used by roles/openvpn/tasks/configure.yml in a set_fact loop over all play hosts:
``openvpn_client_list | default([]) | bodsch.core.openvpn_clients(hostvars[item])``.
"""

from __future__ import annotations

import copy

import pytest

from ansible_collections.bodsch.core.plugins.filter.openvpn import FilterModule


def openvpn_clients(data, hostvars):
    return FilterModule().filters()["openvpn_clients"](data, hostvars)


ALICE = {"name": "alice", "state": "present"}
BOB = {"name": "bob", "state": "present"}


def test_appends_the_mobile_clients_of_a_host():
    assert openvpn_clients([ALICE], {"openvpn_mobile_clients": [BOB]}) == [ALICE, BOB]


def test_input_list_is_not_changed():
    """The filter used to extend the caller's list in place (data += client)."""
    data = [ALICE]
    hostvars = {"openvpn_mobile_clients": [BOB]}
    before = copy.deepcopy(data)

    result = openvpn_clients(data, hostvars)

    assert data == before
    assert result is not data
    assert hostvars == {"openvpn_mobile_clients": [BOB]}


@pytest.mark.parametrize(
    "hostvars",
    [{}, {"openvpn_mobile_clients": []}, {"openvpn_mobile_clients": None},
     {"openvpn_mobile_clients": "alice"}],
)
def test_hosts_without_mobile_clients(hostvars):
    assert openvpn_clients([ALICE], hostvars) == [ALICE]


def test_empty_start():
    assert openvpn_clients(None, {"openvpn_mobile_clients": [BOB]}) == [BOB]
    assert openvpn_clients([], {"openvpn_mobile_clients": [BOB]}) == [BOB]
