# python 3 headers, required if submitting to Ansible
from __future__ import annotations

import copy
import os
import re

from ansible.plugins.test.core import version_compare
from ansible.utils.display import Display

display = Display()


class FilterModule:
    """syslog-ng configuration filters."""

    def filters(self):
        return {
            "get_service": self.get_service,
            "log_directories": self.log_directories,
            "syslog_network_definition": self.syslog_network_definition,
            "verify_syslog_options": self.verify_syslog_options,
        }

    def get_service(self, data, search_for):
        """
        Return the service name (without C(.service)) of the first key in O(data)
        that starts with O(search_for), or None.
        """
        display.vv(f"bodsch.core.get_service(self, {data}, {search_for})")

        name = None
        regex_list_compiled = re.compile(f"^{search_for}.*")

        match = {k: v for k, v in data.items() if re.match(regex_list_compiled, k)}

        display.vv(f"found: {match}  {type(match)} {len(match)}")

        if isinstance(match, dict) and len(match) > 0:
            values = list(match.values())[0]
            name = values.get("name", search_for).replace(".service", "")

        display.vv(f"= result {name}")

        return name

    def log_directories(self, data, base_directory):
        """
        return a list of directories
        """
        display.vv(f"bodsch.core.log_directories(self, {data}, {base_directory})")

        log_dirs = []
        log_files = sorted(
            [v.get("file_name") for k, v in data.items() if v.get("file_name")]
        )
        unique = list(dict.fromkeys(log_files))
        for d in unique:
            if "/$" in d:
                clean_dir_name = d.split("/$")[0]
                log_dirs.append(clean_dir_name)

        unique_dirs = list(dict.fromkeys(log_dirs))

        log_dirs = []

        for file_name in unique_dirs:
            full_file_name = os.path.join(base_directory, file_name)
            log_dirs.append(full_file_name)

        # display.v(f"= result {log_dirs}")
        return log_dirs

    def syslog_network_definition(self, data, conf_type="source"):
        """
        Render a network source/destination dict as syslog-ng option values.

        Booleans become C((yes)) / C((no)), strings are quoted, lists are comma joined,
        nested dicts are handled recursively; a plain string is returned unchanged.
        """
        display.vv(f"bodsch.core.syslog_network_definition({data}, {conf_type})")

        def as_boolean(value):
            return "yes" if value else "no"

        def as_string(value):
            return f'"{value}"'

        def as_list(value):
            return ", ".join(value)

        res = {}
        if isinstance(data, dict):
            # 'ip' always comes first: in a destination it is the positional host argument.
            if "ip" in data:
                value = data["ip"]
                res["ip"] = f"({value})" if conf_type == "source" else f'"{value}"'

            for key, value in data.items():
                if key == "ip":
                    continue

                if isinstance(value, bool):
                    value = f"({as_boolean(value)})"
                elif isinstance(value, str):
                    value = f"({as_string(value)})"
                elif isinstance(value, int):
                    value = f"({value})"
                elif isinstance(value, list):
                    value = f"({as_list(value)})"
                elif isinstance(value, dict):
                    value = self.syslog_network_definition(value, conf_type)

                res.update({key: value})

        if isinstance(data, str):
            res = data

        # display.v(f"= res {res}")
        return res

    def verify_syslog_options(self, data, version):
        """
        Adapt global options to the syslog-ng version.

        From 4.1 on C(stats_freq) moves to C(stats.freq); below 4.1 C(stats) is removed.
        """
        display.vv(f"bodsch.core.verify_syslog_options({data}, {version})")

        # work on a copy: syslog_options belongs to the caller
        data = copy.deepcopy(data)

        if version_compare(str(version), "4.1", ">="):
            if data.get("stats_freq") is not None:
                stats_freq = data.pop("stats_freq")
                """
                    obsoleted keyword, please update your configuration; keyword='stats_freq'
                    change='Use the stats() block. E.g. stats(freq(1));
                """
                # sicherstellen, dass 'stats' ein dict ist
                if not isinstance(data.get("stats"), dict):
                    data["stats"] = {}

                data["stats"]["freq"] = stats_freq

        if version_compare(str(version), "4.1", "<"):
            data.pop("stats", None)  # kein KeyError

        # display.v(f"= result {data}")
        return data
