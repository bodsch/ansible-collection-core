# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""syslog-ng filters (plugins/filter/syslog_ng.py), used by roles/syslog_ng.

- syslog_network_definition: templates/conf.d/sources.conf.j2 and destinations.conf.j2.
  In a destination the host is a positional argument and must come first:
  ``network("10.0.0.1" port(514))``.
- verify_syslog_options: templates/syslog-ng.conf.j2 with ``syslog_options``.
"""

from __future__ import annotations

import copy

import pytest

from ansible_collections.bodsch.core.plugins.filter.syslog_ng import FilterModule

FILTERS = FilterModule().filters()


def net(data, conf_type="source"):
    return FILTERS["syslog_network_definition"](data, conf_type)


def verify(data, version):
    return FILTERS["verify_syslog_options"](data, version)


# --- syslog_network_definition -------------------------------------------------------


def test_source_definition():
    assert net({"ip": "0.0.0.0", "port": 5140, "transport": "tcp"}) == {
        "ip": "(0.0.0.0)",
        "port": "(5140)",
        "transport": '("tcp")',
    }


def test_destination_host_is_quoted():
    assert net({"ip": "10.0.0.1", "port": 514}, "destination") == {
        "ip": '"10.0.0.1"',
        "port": "(514)",
    }


@pytest.mark.parametrize("conf_type", ["source", "destination"])
def test_keys_before_ip_are_kept(conf_type):
    """``ip`` used to replace the whole result, dropping every key before it."""
    result = net({"port": 514, "transport": "udp", "ip": "10.0.0.1"}, conf_type)
    assert set(result) == {"ip", "port", "transport"}
    assert result["port"] == "(514)"


def test_ip_comes_first_in_a_destination():
    result = net({"port": 514, "ip": "10.0.0.1"}, "destination")
    assert list(result) == ["ip", "port"]


def test_value_types():
    result = net({"keep_alive": True, "flags": ["no-parse", "syslog-protocol"]})
    assert result == {"keep_alive": "(yes)", "flags": "(no-parse, syslog-protocol)"}


def test_nested_dict():
    result = net({"ip": "0.0.0.0", "tls": {"peer_verify": False, "key_file": "/k"}})
    assert result["tls"] == {"peer_verify": "(no)", "key_file": '("/k")'}


def test_plain_string_is_returned_unchanged():
    assert net("localhost") == "localhost"


def test_network_definition_does_not_change_its_input():
    data = {"port": 514, "ip": "10.0.0.1", "tls": {"peer_verify": False}}
    before = copy.deepcopy(data)
    net(data, "destination")
    assert data == before


# --- verify_syslog_options -----------------------------------------------------------


def test_stats_freq_moves_to_stats_from_4_1():
    assert verify({"stats_freq": 0, "use_dns": False}, "4.8") == {
        "use_dns": False,
        "stats": {"freq": 0},
    }


def test_existing_stats_block_is_extended():
    assert verify({"stats_freq": 10, "stats": {"level": 1}}, "4.1") == {
        "stats": {"level": 1, "freq": 10}
    }


def test_stats_removed_below_4_1():
    assert verify({"stats": {"freq": 1}, "stats_freq": 1}, "3.38") == {"stats_freq": 1}


@pytest.mark.parametrize("version", ["3.38", "4.8"])
def test_verify_does_not_change_its_input(version):
    """It used to pop keys from (and write into) the caller's syslog_options."""
    data = {"stats_freq": 10, "stats": {"level": 1}, "use_dns": False}
    before = copy.deepcopy(data)
    verify(data, version)
    assert data == before


# --- get_service / log_directories (characterisation) --------------------------------


def test_get_service():
    services = {"syslog-ng.service": {"name": "syslog-ng.service", "state": "running"}}
    assert FILTERS["get_service"](services, "syslog-ng") == "syslog-ng"
    assert FILTERS["get_service"](services, "rsyslog") is None


def test_log_directories():
    logs = {
        "a": {"file_name": "remote/$HOST.log"},
        "b": {"file_name": "remote/$HOST.log"},
        "c": {"file_name": "messages"},
        "d": {},
    }
    assert FILTERS["log_directories"](logs, "/var/log") == ["/var/log/remote"]
