# python 3 headers, required if submitting to Ansible
from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any

from ansible.errors import AnsibleFilterError
from ansible.utils.display import Display

display = Display()

DOCUMENTATION = r"""
---
module: f2b_merge_jails
version_added: "1.0.0"
author:
  - "Bodo Schulz (@bodsch) <me+ansible@bodsch.me>"

short_description: Merge Fail2Ban jail definitions by name.
description:
  - Merge two lists of Fail2Ban jail definitions.
  - Entries are matched by their C(name) attribute.
  - If a jail exists in both input lists, the resulting jail is built by
    merging both dictionaries, with values from the second list taking
    precedence.
  - Jails that only exist in one list are preserved unchanged.
  - The final result is sorted by the C(name) field.

notes:
  - This file implements Ansible filter plugins.
  - The filter is exposed as C(f2b_merge_jails).
  - The filter expects both inputs to be lists of dictionaries containing a
    C(name) key.

options: {}
"""

EXAMPLES = r"""
- name: Merge jail defaults with user-defined jail overrides
  ansible.builtin.set_fact:
    merged_jails: "{{ fail2ban_jail_defaults | bodsch.core.f2b_merge_jails(fail2ban_jails) }}"

- name: Example input and merged output
  ansible.builtin.set_fact:
    fail2ban_jail_defaults:
      - name: sshd
        enabled: true
        port: ssh
        bantime: 600
      - name: nginx-http-auth
        enabled: false
    fail2ban_jails:
      - name: sshd
        bantime: 3600
      - name: dovecot
        enabled: true
    merged_jails: "{{ fail2ban_jail_defaults | bodsch.core.f2b_merge_jails(fail2ban_jails) }}"
"""

RETURN = r"""
_value:
  description:
    - Sorted list of merged jail definitions.
    - Each item is a dictionary representing one Fail2Ban jail.
    - Matching entries are merged by C(name), and values from the second input
      list override values from the first input list.
  type: list
  elements: dict
  returned: always
  sample:
    - name: dovecot
      enabled: true
    - name: nginx-http-auth
      enabled: false
    - name: sshd
      enabled: true
      port: ssh
      bantime: 3600
"""


class FilterModule:
    """
    Ansible filter plugin for merging Fail2Ban jail definitions.

    The plugin exposes a filter:
    C(f2b_merge_jails)
    """

    def filters(self) -> dict[str, Any]:
        """
        Return the filter mapping exposed to Ansible.

        Returns:
            dict: Mapping of filter names to callables.
        """
        return {
            "f2b_merge_jails": self.merge_jails,
        }

    def __sort_list(
        self,
        items: Sequence[Mapping[str, Any]],
        sort_key: str,
    ) -> list[dict[str, Any]]:
        """
        Return a new list sorted by the given dictionary key (stable).

        Args:
            items: Sequence of dictionaries to sort (already copies).
            sort_key: Dictionary key used for sorting.

        Returns:
            list: Sorted list.
        """
        return sorted(items, key=lambda item: item.get(sort_key, ""))

    def __validate_entries(
        self,
        value: Sequence[Mapping[str, Any]],
        variable_name: str,
    ) -> list[dict[str, Any]]:
        """
        Validate and normalize the input jail list.

        Args:
            value: Input sequence expected to contain dictionaries with a
                C(name) key.
            variable_name: Human-readable variable name used in error messages.

        Returns:
            list: Normalized list of copied dictionaries.

        Raises:
            AnsibleFilterError: If the input is not a sequence of dictionaries
                containing a C(name) key.
        """
        if value is None:
            return []

        if not isinstance(value, (list, tuple)):
            raise AnsibleFilterError(
                f"{variable_name} must be a list of dictionaries, got {type(value).__name__}."
            )

        result: list[dict[str, Any]] = []

        for index, item in enumerate(value):
            if not isinstance(item, Mapping):
                raise AnsibleFilterError(
                    f"{variable_name}[{index}] must be a dictionary, got {type(item).__name__}."
                )

            if "name" not in item:
                raise AnsibleFilterError(
                    f"{variable_name}[{index}] is missing the required 'name' key."
                )

            result.append(deepcopy(dict(item)))

        return result

    def merge_jails(
        self,
        defaults: Sequence[Mapping[str, Any]],
        data: Sequence[Mapping[str, Any]],
    ) -> list[dict[str, Any]]:
        """
        Merge two lists of Fail2Ban jail definitions by jail name.

        The function matches entries by their C(name) key. If a jail exists in
        both lists, the result is a dictionary merge where values from C(data)
        override values from C(defaults). Jails present in only one list are
        preserved unchanged. The final result is sorted by C(name).

        Args:
            defaults: Base jail definitions.
            data: Override jail definitions.

        Returns:
            list: Sorted list of merged jail dictionaries.
        """
        display.vv(f"bodsch.core.f2b_merge_jails(defaults={defaults}, data={data})")

        normalized_defaults = self.__validate_entries(defaults, "defaults")
        normalized_data = self.__validate_entries(data, "data")

        # first default per name wins, like the former linear search
        defaults_by_name: dict[Any, dict[str, Any]] = {}
        for item in normalized_defaults:
            defaults_by_name.setdefault(item["name"], item)

        result: list[dict[str, Any]] = []
        consumed_default_names = set()

        for item in normalized_data:
            jail_name = item["name"]
            default_item = defaults_by_name.get(jail_name)

            if default_item is None:
                result.append(item)
            else:
                # shallow merge: values from data replace the default's values
                result.append({**deepcopy(default_item), **item})
                consumed_default_names.add(jail_name)

        remaining_defaults = [
            item
            for item in normalized_defaults
            if item["name"] not in consumed_default_names
        ]

        return self.__sort_list(result + remaining_defaults, "name")
