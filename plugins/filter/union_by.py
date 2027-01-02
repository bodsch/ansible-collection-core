# (c) 2020-2023, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

from ansible.errors import AnsibleFilterError
from ansible.utils.display import Display

display = Display()


class FilterModule:
    """Filter union_by."""

    def filters(self):
        return {
            "union_by": self.union,
        }

    def union(self, data, defaults, union_by):
        """
        Merge a list of dicts into a list of default dicts by one key.

        The defaults keep their order. An entry of ``data`` whose ``union_by`` value
        matches a default replaces that default completely. Entries of ``data``
        without a matching default (or without the key) are appended in their order.
        A key value that occurs more than once in ``data`` fails.
        Neither argument is changed.

        Example::

            {{ docker_python_packages | bodsch.core.union_by(docker_defaults_python_packages, union_by='name') }}
        """
        for arg_name, value in (("data", data), ("defaults", defaults)):
            if not isinstance(value, list) or not all(isinstance(x, dict) for x in value):
                raise AnsibleFilterError(
                    f"union_by: '{arg_name}' must be a list of dicts, got {value!r}"
                )

        overrides = {}
        appended = []
        for entry in data:
            key = entry.get(union_by)
            if key is None:
                appended.append(entry)
            elif key in overrides:
                raise AnsibleFilterError(
                    f"union_by: '{union_by}' value {key!r} occurs more than once in 'data'"
                )
            else:
                overrides[key] = entry

        result = []
        used = set()
        for entry in defaults:
            key = entry.get(union_by)
            if key is not None and key in overrides:
                if key not in used:
                    result.append(dict(overrides[key]))
                    used.add(key)
            else:
                result.append(dict(entry))

        result.extend(dict(entry) for key, entry in overrides.items() if key not in used)
        result.extend(dict(entry) for entry in appended)

        display.vv(f"= {result}")
        return result
