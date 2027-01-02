# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

from ansible.errors import AnsibleFilterError
from ansible.utils.display import Display

display = Display()


class FilterModule:
    """Filter fstypes for the mount role."""

    def filters(self):
        return {"fstypes": self.fstypes}

    def fstypes(self, data):
        """
        Return the ``fstype`` of every entry of a mount_devices list, in order.

        ``fstype`` is required for every entry; a missing one fails with the
        entry's mountpoint and source. ``None`` counts as an empty list.

        Example::

            mount_fstypes: "{{ mount_devices | bodsch.core.fstypes }}"
        """
        display.vv(f"bodsch.core.fstypes({data})")

        if data is None:
            return []

        if not isinstance(data, list):
            raise AnsibleFilterError(f"fstypes: expected a list of mount definitions, got {data!r}")

        result = []
        for entry in data:
            if not isinstance(entry, dict):
                raise AnsibleFilterError(f"fstypes: every mount definition must be a dict, got {entry!r}")
            if not entry.get("fstype"):
                raise AnsibleFilterError(
                    f"fstypes: mount definition for mountpoint {entry.get('mountpoint')!r} "
                    f"(source {entry.get('source')!r}) has no 'fstype'"
                )
            result.append(entry["fstype"])

        display.vv(f"= {result}")

        return result
