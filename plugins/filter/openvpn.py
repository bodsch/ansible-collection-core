# (c) 2025, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

from ansible.utils.display import Display

display = Display()


class FilterModule:
    """OpenVPN client list filters."""

    def filters(self):
        return {
            "openvpn_clients": self.openvpn_clients,
        }

    def openvpn_clients(self, data, hostvars):
        """
        Return O(data) plus the C(openvpn_mobile_clients) list of one host.

        Returns a new list; O(data) is not changed. Hosts without a client list add nothing.

        Example (in a set_fact loop over ansible_play_hosts)::

            openvpn_client_list: "{{ openvpn_client_list | default([]) | bodsch.core.openvpn_clients(hostvars[item]) }}"
        """
        display.vv(f"bodsch.core.openvpn_clients({data}, {hostvars})")

        result = list(data or [])

        client = hostvars.get("openvpn_mobile_clients", None)
        if client and isinstance(client, list):
            result.extend(client)

        return result
