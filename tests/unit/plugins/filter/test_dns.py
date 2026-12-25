# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.dns_lookup filter (plugins/filter/dns.py)"""

from __future__ import annotations

import importlib

import pytest

from ansible.errors import AnsibleFilterError

from ansible_collections.bodsch.core.tests.unit.helpers import blocked_imports

MODULE = "ansible_collections.bodsch.core.plugins.filter.dns"


def _filter():
    return importlib.import_module(MODULE).FilterModule().filters()["dns_lookup"]


@pytest.fixture
def calls(monkeypatch):
    """Replace module_utils' dns_lookup; record what the filter passes on."""
    mod = importlib.import_module(MODULE)
    recorded = []

    def fake(name, timeout, resolvers):
        recorded.append((name, timeout, resolvers))
        return {"addrs": ["192.0.2.1"], "error": False, "error_msg": "", "name": name}

    monkeypatch.setattr(mod, "dns_lookup", fake)
    return recorded


def test_filter_without_dnspython_raises_filter_error_naming_the_filter():
    """The filter file must still load; using it says which filter needs what."""
    with blocked_imports(("dns",)):
        dns_lookup = _filter()
        with pytest.raises(AnsibleFilterError, match=r"dns_lookup.*dnspython"):
            dns_lookup("example.org")


def test_filter_passes_result_through(calls):
    result = _filter()("example.org", 5, ["127.0.0.1", "2001:db8::53"])

    assert result["addrs"] == ["192.0.2.1"]
    assert calls == [("example.org", 5.0, ["127.0.0.1", "2001:db8::53"])]


def test_default_uses_system_resolvers_not_a_public_service(calls):
    _filter()("host.lan")
    assert calls == [("host.lan", 3.0, None)]


@pytest.mark.parametrize("timeout", ["5", 5, 5.0])
def test_numeric_timeout_strings_are_accepted(calls, timeout):
    _filter()("example.org", timeout)
    assert calls[0][1] == 5.0


@pytest.mark.parametrize("name", [None, ""])
def test_empty_name_is_passed_on_as_error_result(calls, name):
    """Empty names are not a usage error: module_utils answers with an error result."""
    _filter()(name)
    assert calls == [(name, 3.0, None)]


@pytest.mark.parametrize("args, message", [
    ((42,), "dns_name must be a string"),
    (("example.org", "abc"), "timeout must be a positive number"),
    (("example.org", 0), "timeout must be a positive number"),
    (("example.org", True), "timeout must be a positive number"),
    (("example.org", 3, "192.0.2.53"), "dns_resolvers must be a list"),
    (("example.org", 3, ["ns1.example"]), "not an IP address: 'ns1.example'"),
    (("example.org", 3, [53]), "not an IP address: 53"),
])
def test_invalid_input_raises_filter_error(calls, args, message):
    with pytest.raises(AnsibleFilterError, match="dns_lookup") as err:
        _filter()(*args)
    assert message in str(err.value)
    assert calls == []
