# python 3 headers, required if submitting to Ansible
from __future__ import annotations

from ansible.utils.display import Display

display = Display()


class FilterModule:
    """OpenVPN client filters: persistent pool and client type."""

    def filters(self):
        return {
            "persistent_pool": self.persistent_pool,
            "clients_type": self.clients_type,
        }

    def persistent_pool(self, data):
        """
        Return name, state and static_ip of every client that has a static_ip.
        """
        result = []

        for i in data:
            name = i.get("name")
            if i.get("static_ip", None) is not None:
                d = dict(
                    name=name,
                    state=i.get("state", "present"),
                    static_ip=i.get("static_ip"),
                )
                result.append(d)

        display.v(f" = result : {result}")
        return result

    def clients_type(self, data, type="static"):
        """
        Select clients by type: C(static) returns clients without O(roadrunner),
        C(roadrunner) those with O(roadrunner=true).
        """
        result = []

        for d in data:
            roadrunner = d.get("roadrunner", False)

            if type == "static" and not roadrunner:
                result.append(d)

            if type == "roadrunner" and roadrunner:
                result.append(d)

        display.v(f" = result : {result}")
        return result
