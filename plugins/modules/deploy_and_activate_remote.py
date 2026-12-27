#!/usr/bin/python
# -*- coding: utf-8 -*-

# (c) 2026, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""
deploy_and_activate_remote.py

Remote worker module for the deploy_and_activate action plugin.
This module expects that src_dir (when copy=true) is available on the remote host.
"""

from __future__ import annotations

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.bodsch.core.plugins.module_utils.versioned_deployment import (
    BinaryDeploy,
)

DOCUMENTATION = r"""
---
module: deploy_and_activate_remote
short_description: Remote worker of the deploy_and_activate action plugin
version_added: "2.10.0"
description:
  - Copies binaries into a versioned installation directory, sets owner, group, mode and
    Linux file capabilities, and points activation symlinks at them.
  - This module is called by the C(bodsch.core.deploy_and_activate) action plugin, which
    also transfers controller-local files. Use the action plugin in playbooks.
  - With O(check_only=true) or in check mode nothing is changed; the result contains the
    plan instead.
options:
  install_dir:
    description:
      - Versioned installation directory on the target host.
    type: path
    required: true
  link_dir:
    description:
      - Directory where activation symlinks are created.
    type: path
    default: /usr/bin
  src_dir:
    description:
      - Directory on the target host that holds the binaries to copy.
      - Required when O(copy=true).
    type: path
    required: false
  copy:
    description:
      - Copy the binaries from O(src_dir) into O(install_dir).
      - With C(false) the binaries must already be in O(install_dir).
    type: bool
    default: true
  items:
    description:
      - Binaries to deploy.
      - Each item has C(name) (required, file name in O(install_dir)), C(src) (file name in
        O(src_dir), default C(name)), C(link_name) (symlink name in O(link_dir), default
        C(name)) and C(capability) (for example C(cap_net_raw+ep)).
    type: list
    elements: dict
    required: true
  activation_name:
    description:
      - Item C(name) or C(link_name) whose symlink decides RV(activated).
      - Defaults to the first item.
    type: str
    required: false
  owner:
    description:
      - Owner name or uid for deployed binaries.
    type: str
    required: false
  group:
    description:
      - Group name or gid for deployed binaries.
    type: str
    required: false
  mode:
    description:
      - File mode for deployed binaries, as octal string such as C("0755").
      - An unquoted YAML number such as C(0755) is read by YAML as an octal number and works too.
    type: raw
    default: "0755"
  cleanup_on_failure:
    description:
      - Remove O(install_dir) if an error occurs while applying changes and the directory
        was created by this run. An existing O(install_dir) (e.g. the active version) is kept.
    type: bool
    default: true
  check_only:
    description:
      - Only compute the plan, change nothing.
    type: bool
    default: false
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
    platforms: linux
author:
  - "Bodo Schulz (@bodsch) <me+ansible@bodsch.me>"
"""

EXAMPLES = r"""
- name: Probe what a deployment would change (normally done by the action plugin)
  bodsch.core.deploy_and_activate_remote:
    install_dir: /usr/local/opt/logstream_exporter/1.0.0
    src_dir: /var/cache/ansible/logstream_exporter/1.0.0
    items:
      - name: logstream-exporter
        capability: cap_net_raw+ep
    check_only: true
  register: probe
"""

RETURN = r"""
changed:
  description:
    - Whether anything changed.
    - In check mode whether anything would change (same as RV(needs_update)); always C(false) with O(check_only=true).
  type: bool
  returned: always
  sample: false
activated:
  description: Whether the activation symlink points into O(install_dir).
  type: bool
  returned: always
  sample: true
needs_update:
  description: Whether any operation would be required.
  type: bool
  returned: always
  sample: false
plan:
  description: Per-item plan; maps each item name to C(copy), C(perms), C(cap) and C(link) booleans.
  type: dict
  returned: with O(check_only=true) or in check mode
  sample: {"logstream-exporter": {"copy": false, "perms": false, "cap": false, "link": false}}
details:
  description: Per-item change details; maps each item name to C(copied), C(perms), C(cap) and C(link) booleans.
  type: dict
  returned: when changes were applied
  sample: {"logstream-exporter": {"copied": true, "perms": true, "cap": false, "link": true}}
"""


def main() -> None:
    module = AnsibleModule(
        argument_spec={
            "install_dir": {"type": "path", "required": True},
            "link_dir": {"type": "path", "default": "/usr/bin"},
            "src_dir": {"type": "path", "required": False},
            "copy": {"type": "bool", "default": True},
            "items": {"type": "list", "elements": "dict", "required": True},
            "activation_name": {"type": "str", "required": False},
            "owner": {"type": "str", "required": False},
            "group": {"type": "str", "required": False},
            # raw: an unquoted YAML 0640 arrives as int 416; as str it would become "416" (0o416).
            "mode": {"type": "raw", "default": "0755"},
            "cleanup_on_failure": {"type": "bool", "default": True},
            "check_only": {"type": "bool", "default": False},
        },
        supports_check_mode=True,
    )

    BinaryDeploy(module).run()


if __name__ == "__main__":
    main()
