# (c) 2020-2023, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

from ansible.utils.display import Display

display = Display()


class FilterModule:
    """List comparison and upgrade detection filters."""

    def filters(self):
        return {
            "compare_list": self.compare_list,
            "upgrade": self.upgrade,
        }

    def compare_list(self, data_list, compare_to_list):
        """
        Return the items of O(data_list) that are also in O(compare_to_list), in the order of O(data_list).
        """
        display.vv(f"bodsch.core.compare_list({data_list}, {compare_to_list})")

        result = []

        for i in data_list:
            if i in compare_to_list:
                result.append(i)

        display.vv(f"return : {result}")
        return result

    def upgrade(self, install_path, bin_path=None):
        """
        Return True when O(bin_path) is a plain file (not a symlink), i.e. an old
        installation that has to be replaced by the versioned layout.

        Both arguments are registered ansible.builtin.stat results. A result without
        C(stat) (failed or skipped task) counts as "does not exist".
        O(install_path) is accepted for compatibility; it does not change the result.
        Without O(bin_path) the piped value is taken as the stat result of the binary
        (C(stat_binary | bodsch.core.upgrade)).
        """
        display.vv(f"bodsch.core.upgrade({install_path}, {bin_path})")

        if bin_path is None:
            bin_path = install_path
        bin_stat = (bin_path or {}).get("stat") or {}
        result = bool(bin_stat.get("exists", False) and not bin_stat.get("islnk", False))

        display.vv(f"return : {result}")
        return result
