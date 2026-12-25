# (c) 2020-2023, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0


import ipaddress

from ansible.errors import AnsibleFilterError
from ansible.utils.display import Display
from ansible_collections.bodsch.core.plugins.module_utils.dns_lookup import dns_lookup

display = Display()

FILTER = "bodsch.core.dns_lookup"


def _timeout(value):
    """Positive number, or a string holding one (templating often yields strings)."""
    if not isinstance(value, bool):
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = None
        if number is not None and number > 0:
            return number
    raise AnsibleFilterError(f"{FILTER}: timeout must be a positive number, got {value!r}")


def _resolvers(value):
    """None (use the system resolvers) or a list of nameserver IP addresses."""
    if value is None:
        return None
    if not isinstance(value, (list, tuple)):
        raise AnsibleFilterError(
            f"{FILTER}: dns_resolvers must be a list of IP addresses, got {type(value).__name__} {value!r}"
            " (write ['192.0.2.53'] for a single resolver)"
        )
    for entry in value:
        try:
            if not isinstance(entry, str):
                raise ValueError(entry)  # ipaddress would turn 53 into 0.0.0.53
            ipaddress.ip_address(entry)
        except ValueError:
            raise AnsibleFilterError(f"{FILTER}: dns_resolvers entry is not an IP address: {entry!r}") from None
    return list(value)


class FilterModule:
    def filters(self):
        return {"dns_lookup": self.lookup}

    def lookup(self, dns_name, timeout=3, dns_resolvers=None):
        """
        Resolve a name (A and AAAA records), return the result as a dictionary.

        Without dns_resolvers the system resolvers (/etc/resolv.conf) are used.

        Result, also for DNS errors:
        {'addrs': [], 'error': True, 'error_msg': 'No such domain', 'name': 'instance'}

        Invalid arguments or a missing dnspython raise AnsibleFilterError.
        """
        if dns_name is not None and not isinstance(dns_name, str):
            raise AnsibleFilterError(f"{FILTER}: dns_name must be a string, got {type(dns_name).__name__} {dns_name!r}")
        timeout = _timeout(timeout)
        dns_resolvers = _resolvers(dns_resolvers)

        display.vv(f"{FILTER}({dns_name}, {timeout}, {dns_resolvers})")

        try:
            result = dns_lookup(dns_name, timeout, dns_resolvers)
        except RuntimeError as exc:  # dnspython missing on the controller
            raise AnsibleFilterError(f"{FILTER}: {exc}") from exc

        display.vv(f"= return : {result}")

        return result
