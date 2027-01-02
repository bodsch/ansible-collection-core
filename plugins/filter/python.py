# (c) 2020-2025, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

from ansible.errors import AnsibleFilterError
from ansible.utils.display import Display

display = Display()


def _as_list(value, name):
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        raise AnsibleFilterError(
            f"python_extra_args: '{name}' must be a list, got {type(value).__name__}"
        )
    return [str(v) for v in value]


class FilterModule:
    """Filters for Python package installations."""

    def filters(self):
        return {"python_extra_args": self.python_extra_args}

    def python_extra_args(
        self, data, python_version, extra_args=None, break_system_packages=True
    ):
        """
        Build the extra_args string for ansible.builtin.pip.

        The piped list and O(extra_args) are combined in this order, duplicates are
        dropped (first one wins). From Python 3.11 on, C(--break-system-packages) is
        appended unless O(break_system_packages) is false.

        Example::

            extra_args: "{{ my_pip_args | default([]) | bodsch.core.python_extra_args(python_version=ansible_facts.python.version) }}"
        """
        args = _as_list(data, "data") + _as_list(extra_args, "extra_args")

        major = int(python_version.get("major"))
        minor = int(python_version.get("minor"))

        if (major, minor) >= (3, 11) and break_system_packages:
            args.append("--break-system-packages")

        result = " ".join(dict.fromkeys(args))

        display.vv(f"= {result}")
        return result
