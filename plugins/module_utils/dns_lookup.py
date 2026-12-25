# -*- coding: utf-8 -*-

# (c) 2020-2026, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""
Utility helpers for DNS lookups used by Ansible collection code.

This file currently exposes a single public function, ``dns_lookup()``, which
performs a DNS lookup by using dnspython and returns a normalized dictionary
result that can be consumed by higher-level modules or plugins.
"""

from __future__ import absolute_import, print_function

import traceback
from typing import Any, Dict, List, Optional, Sequence, Union

from ansible.module_utils.basic import missing_required_lib

try:
    import dns.exception
    import dns.resolver
    from dns.resolver import Resolver
except ImportError:
    HAS_DNSPYTHON = False
    DNSPYTHON_IMPORT_ERROR = traceback.format_exc()
else:
    HAS_DNSPYTHON = True
    DNSPYTHON_IMPORT_ERROR = None

__metaclass__ = type

DnsLookupResult = Dict[str, Any]


def _error_result(name: Optional[str], message: str) -> DnsLookupResult:
    """
    Build a normalized error result dictionary.

    Args:
        name: DNS name that was requested.
        message: Human-readable error message.

    Returns:
        dict: Result payload with a stable schema.
    """
    return {
        "addrs": [],
        "error": True,
        "error_msg": message,
        "name": name,
    }


def _success_result(name: str, addresses: Sequence[str]) -> DnsLookupResult:
    """
    Build a normalized success result dictionary.

    Args:
        name: DNS name that was resolved.
        addresses: Resolved IP address list.

    Returns:
        dict: Result payload with a stable schema.
    """
    return {
        "addrs": list(addresses),
        "error": False,
        "error_msg": "",
        "name": name,
    }


def _resolve_addresses(resolver, name: str) -> List[str]:
    """
    Query A and AAAA records and return all addresses, IPv4 first.

    A name that has only one of the two record types resolves. NoAnswer is raised
    only when neither type has an answer; every other error propagates at once.
    """
    addresses: List[str] = []
    answered = False

    for rdtype in ("A", "AAAA"):
        try:
            records = resolver.resolve(name, rdtype)
        except dns.resolver.NoAnswer:
            continue
        answered = True
        addresses.extend(record.address for record in records)

    if not answered:
        raise dns.resolver.NoAnswer()

    return addresses


def dns_lookup(
    dns_name: Optional[str],
    timeout: Union[int, float] = 3,
    dns_resolvers: Optional[Sequence[str]] = None,
) -> DnsLookupResult:
    """
    Perform a DNS lookup (A and AAAA) and return a normalized dictionary result.

    The returned dictionary always contains the keys ``addrs``, ``error``,
    ``error_msg``, and ``name``. ``addrs`` lists IPv4 addresses first, then IPv6.

    Args:
        dns_name: DNS name to resolve.
        timeout: Resolver timeout and lifetime in seconds, per record type.
        dns_resolvers: Optional list of nameserver IP addresses. Without it the
            system configuration (/etc/resolv.conf) is used; with it the system
            configuration is not read at all.

    Returns:
        dict: Normalized lookup result.

    Raises:
        RuntimeError: dnspython is not installed. This is deliberately not an
            error result: callers would read it as "name does not resolve".
    """
    if not HAS_DNSPYTHON:
        raise RuntimeError(missing_required_lib("dnspython"))

    normalized_name = dns_name.strip() if isinstance(dns_name, str) else dns_name

    if not normalized_name:
        return _error_result(
            normalized_name,
            "No DNS name for resolving given",
        )

    try:
        if dns_resolvers:
            resolver = Resolver(configure=False)
            resolver.nameservers = list(dns_resolvers)
        else:
            resolver = Resolver()
        resolver.timeout = float(timeout)
        resolver.lifetime = float(timeout)

        return _success_result(normalized_name, _resolve_addresses(resolver, normalized_name))

    except dns.resolver.NXDOMAIN:
        return _error_result(normalized_name, "No such domain")

    except dns.resolver.NoAnswer:
        return _error_result(normalized_name, "No DNS answer received")

    except dns.resolver.NoNameservers as exc:
        return _error_result(normalized_name, repr(exc))

    except dns.resolver.Timeout:
        return _error_result(normalized_name, "Timed out while resolving")

    except dns.resolver.NoResolverConfiguration as exc:
        return _error_result(normalized_name, f"No system resolver configuration: {exc}")

    except dns.exception.DNSException as exc:
        return _error_result(
            normalized_name,
            f"Unhandled exception ({repr(exc)})",
        )
