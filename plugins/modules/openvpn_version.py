#!/usr/bin/python
# -*- coding: utf-8 -*-

# (c) 2024-2026, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""
Ansible module to read and parse the installed OpenVPN version.

This module executes ``openvpn --version`` on the target host, extracts the
semantic version string from the command output, and returns both the parsed
version and the raw stdout for troubleshooting purposes.
"""

from __future__ import absolute_import, division, print_function

import re

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.bodsch.core.plugins.module_utils.module_results import finish

# ---------------------------------------------------------------------------------------

DOCUMENTATION = r"""
---
module: openvpn_version
short_description: Read the installed OpenVPN version
version_added: "2.0.0"
author:
  - Bodo Schulz (@bodsch) <me+ansible@bodsch.me>

description:
  - Executes C(openvpn --version) on the target host.
  - Parses the version (C(X.Y.Z), or C(X.Y_<suffix>) for pre-releases and git builds such as
    C(2.7_rc2)) from the output.
  - Returns the full stdout and stdout_lines for troubleshooting.

options: {}

attributes:
  check_mode:
    description: Can run in check_mode and return changed status prediction without modifying target.
    support: full
  diff_mode:
    description: Will return details on what has changed (or possibly needs changing in check_mode), when in diff mode.
    support: none
  platform:
    description: Target OS/families that can be operated against.
    support: full
    platforms: posix
notes:
  - The module only reads the version and also runs in check mode.
  - The module fails if the C(openvpn) binary cannot be found on the target host.

requirements:
  - OpenVPN installed on the target host.
"""

EXAMPLES = r"""
- name: Get OpenVPN version
  bodsch.core.openvpn_version:
  register: openvpn

- name: Print parsed version
  ansible.builtin.debug:
    msg: "OpenVPN version: {{ openvpn.version }}"

- name: Print raw stdout for troubleshooting
  ansible.builtin.debug:
    var: openvpn.stdout_lines
"""

RETURN = r"""
version:
  description:
    - Parsed OpenVPN version (C(X.Y.Z), or e.g. C(2.7_rc2) for a pre-release) if found,
      otherwise C(unknown).
  returned: always
  type: str
  sample: "2.6.8"

stdout:
  description:
    - Raw stdout from C(openvpn --version).
  returned: always
  type: str

stdout_lines:
  description:
    - Stdout split into lines.
  returned: always
  type: list
  elements: str

failed:
  description:
    - Indicates whether parsing the version failed.
  returned: always
  type: bool
msg:
  description:
    - Reason why no version was found.
  returned: when failed
  type: str
"""

# ---------------------------------------------------------------------------------------


class OpenVPN(object):
    """
    Query and parse the installed OpenVPN version.

    The class encapsulates binary discovery, command execution, and extraction
    of the semantic version string from the OpenVPN version output.
    """

    module = None

    def __init__(self, module):
        """
        Initialize the module wrapper and resolve the OpenVPN binary path.

        Args:
            module: Active Ansible module instance used for parameter access,
                logging, and command execution.
        """
        self.module = module

        self._openvpn = module.get_bin_path("openvpn", True)

    def run(self):
        """
        Execute the version lookup workflow.

        The method runs ``openvpn --version``, searches the command output for a
        semantic version string, and returns the parsed version together with
        the raw stdout content.

        Returns:
            dict: Result dictionary containing C(stdout), C(stdout_lines),
            C(failed), and C(version).
        """
        _failed = True
        _version = "unknown"
        _stdout = ""
        _stdout_lines = []

        args = []

        args.append(self._openvpn)
        args.append("--version")

        rc, out = self._exec(args)

        if "OpenVPN" in out:
            pattern = re.compile(
                # X.Y.Z releases, and pre-releases / git builds such as 2.7_rc2 or 2.6_git
                r"OpenVPN (?P<version>[0-9]+\.[0-9]+(?:\.[0-9]+|_[0-9A-Za-z]+)).*", re.MULTILINE
            )
            found = re.search(pattern, out.rstrip())

            if found:
                _version = found.group("version")
                _failed = False
        else:
            _failed = True

        _stdout = f"{out.rstrip()}"
        _stdout_lines = _stdout.split("\n")

        result = dict(
            stdout=_stdout, stdout_lines=_stdout_lines, failed=_failed, version=_version
        )
        if _failed:
            # Without msg Ansible only reports "Module failed: Unknown error."
            result["msg"] = f"Could not find a version in the output of '{self._openvpn} --version'."
        return result

    def _exec(self, commands):
        """
        Execute a command through the Ansible module helper.

        If the command exits with a non-zero return code, stdout and stderr are
        written to the module log for troubleshooting.

        Args:
            commands: Command argument list passed to C(run_command).

        Returns:
            tuple: Two-element tuple containing the return code and stdout.
        """
        rc, out, err = self.module.run_command(commands, check_rc=False)

        if int(rc) != 0:
            self.module.log(msg=f"  rc : '{rc}'")
            self.module.log(msg=f"  out: '{out}'")
            self.module.log(msg=f"  err: '{err}'")

        return rc, out


def main():
    """
    Create the Ansible module instance and execute the version lookup.

    The function defines the argument specification, instantiates the module
    wrapper class, executes the workflow, and returns the final result to
    Ansible.
    """
    args = dict()

    module = AnsibleModule(
        argument_spec=args,
        supports_check_mode=True,
    )

    o = OpenVPN(module)
    result = o.run()

    module.log(msg="= result: {}".format(result))

    finish(module, result)


# import module snippets
if __name__ == "__main__":
    main()
