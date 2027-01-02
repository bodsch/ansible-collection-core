# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core module_utils/dns_lookup

Only the transport is faked: Resolver.resolve (the network call) and
Resolver.read_resolv_conf (the system configuration). Both raise dnspython's own
exception classes, so the mapping to results is tested against the real contract.
"""

from __future__ import annotations

import importlib
from types import SimpleNamespace

import pytest

from ansible_collections.bodsch.core.tests.unit.helpers import blocked_imports

MODULE = "ansible_collections.bodsch.core.plugins.module_utils.dns_lookup"


def _rdata(address):
    """Like dnspython's A/AAAA rdata: has .address and .to_text()."""
    return SimpleNamespace(address=address, to_text=lambda: address)


@pytest.fixture
def answers(monkeypatch):
    """Fake DNS answers per record type: a list of addresses or an exception class.

    Record types without an entry answer with NoAnswer, as a real server does.
    Each call is recorded with the nameservers the resolver was configured with.
    """
    import dns.rdatatype
    import dns.resolver

    mod = importlib.import_module(MODULE)
    table = {}
    calls = []

    def resolve(self, qname, rdtype=dns.rdatatype.A, *args, **kwargs):
        rtype = rdtype if isinstance(rdtype, str) else dns.rdatatype.to_text(rdtype)
        calls.append((qname, rtype, list(self.nameservers)))
        value = table.get(rtype, dns.resolver.NoAnswer)
        if isinstance(value, type) and issubclass(value, Exception):
            raise value()
        return [_rdata(a) for a in value]

    monkeypatch.setattr(mod.Resolver, "resolve", resolve)
    return SimpleNamespace(mod=mod, table=table, calls=calls)


@pytest.fixture
def no_resolv_conf(monkeypatch):
    """A system without /etc/resolv.conf (minimal containers): what dnspython raises then."""
    import dns.resolver

    def read_resolv_conf(self, filename):
        raise dns.resolver.NoResolverConfiguration(f"cannot open {filename}")

    monkeypatch.setattr(dns.resolver.Resolver, "read_resolv_conf", read_resolv_conf)


# --- missing library ---------------------------------------------------------------

def test_imports_without_dnspython_and_reports_it():
    with blocked_imports(("dns",)):
        mod = importlib.import_module(MODULE)
        assert mod.HAS_DNSPYTHON is False
        assert "dns" in mod.DNSPYTHON_IMPORT_ERROR


def test_lookup_without_dnspython_raises_instead_of_pretending_nxdomain():
    """A missing library is a setup error, not 'name does not resolve'."""
    with blocked_imports(("dns",)):
        mod = importlib.import_module(MODULE)
        with pytest.raises(RuntimeError, match="dnspython"):
            mod.dns_lookup("example.org")


# --- answers -----------------------------------------------------------------------

def test_ipv4_and_ipv6_addresses(answers):
    answers.table.update(A=["192.0.2.1"], AAAA=["2001:db8::1"])

    assert answers.mod.dns_lookup(" example.org ", dns_resolvers=["192.0.2.53"]) == {
        "addrs": ["192.0.2.1", "2001:db8::1"], "error": False, "error_msg": "", "name": "example.org",
    }


def test_ipv6_only_host_resolves(answers):
    answers.table.update(AAAA=["2001:db8::1"])  # A: NoAnswer

    result = answers.mod.dns_lookup("v6only.example.org")
    assert result["error"] is False and result["addrs"] == ["2001:db8::1"]


def test_ipv4_only_host_resolves(answers):
    answers.table.update(A=["192.0.2.1"])  # AAAA: NoAnswer

    result = answers.mod.dns_lookup("v4only.example.org")
    assert result["error"] is False and result["addrs"] == ["192.0.2.1"]


def test_no_address_records_at_all(answers):
    result = answers.mod.dns_lookup("mx-only.example.org")  # A and AAAA: NoAnswer
    assert result["error"] is True and result["error_msg"] == "No DNS answer received"


def test_nxdomain_is_an_error_result(answers):
    import dns.resolver

    answers.table.update(A=dns.resolver.NXDOMAIN, AAAA=dns.resolver.NXDOMAIN)
    result = answers.mod.dns_lookup("nope.invalid")
    assert result["error"] is True and result["error_msg"] == "No such domain" and result["addrs"] == []


@pytest.mark.parametrize("name", [None, "", "   "])
def test_empty_name_is_an_error_result(answers, name):
    result = answers.mod.dns_lookup(name)
    assert result["error"] is True and result["error_msg"] == "No DNS name for resolving given"
    assert answers.calls == []


def test_other_dns_errors_are_error_results_not_crashes():
    """An over-long label makes dnspython raise LabelTooLong before any network traffic.

    It is a DNSException, so it must end in the generic error result, not in a crash.
    """
    mod = importlib.import_module(MODULE)
    result = mod.dns_lookup("a" * 64 + ".org", timeout=0.1, dns_resolvers=["192.0.2.1"])
    assert result["error"] is True
    assert result["error_msg"].startswith("Unhandled exception (LabelTooLong")


# --- resolver configuration --------------------------------------------------------

def test_explicit_resolvers_work_without_resolv_conf(answers, no_resolv_conf):
    answers.table.update(A=["192.0.2.1"])

    result = answers.mod.dns_lookup("example.org", dns_resolvers=["192.0.2.53"])

    assert result["error"] is False and result["addrs"] == ["192.0.2.1"]
    assert {ns for call in answers.calls for ns in call[2]} == {"192.0.2.53"}


def test_system_resolvers_missing_is_an_error_result(answers, no_resolv_conf):
    result = answers.mod.dns_lookup("example.org")

    assert result["error"] is True
    assert "cannot open" in result["error_msg"]
    assert answers.calls == []
