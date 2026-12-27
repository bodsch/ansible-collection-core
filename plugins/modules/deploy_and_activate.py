#!/usr/bin/python
# -*- coding: utf-8 -*-

# (c) 2026, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""Documentation of the deploy_and_activate action plugin (plugins/action/deploy_and_activate.py).

The action plugin has no module code of its own; ansible-doc and ansible-test read
the documentation of an action plugin from the module file of the same name.
"""

from __future__ import annotations

DOCUMENTATION = r"""
---
module: deploy_and_activate
short_description: Deploy binaries into a versioned directory and activate them via symlinks (action plugin)
version_added: "2.10.0"
description:
  - Controller-side action plugin that orchestrates a remote worker module.
  - Supports controller-local sources (C(remote_src=false)) via controller->remote staging.
  - Supports remote-local sources (C(remote_src=true)) where binaries already exist on the target host.
options:
  install_dir:
    description:
      - Versioned installation directory on the target host.
    type: path
    required: true
  src_dir:
    description:
      - Directory containing extracted binaries.
      - For C(remote_src=false) this path is on the controller.
      - For C(remote_src=true) this path is on the target host.
    type: path
    required: true
  remote_src:
    description:
      - If true, C(src_dir) is on the remote host (remote->remote copy).
      - If false, C(src_dir) is on the controller (controller->remote staging).
    type: bool
    default: false
  link_dir:
    description:
      - Directory where activation symlinks are created on the target host.
    type: path
    default: /usr/bin
  items:
    description:
      - List of binaries to deploy.
      - Each item supports C(name) (required), optional C(src), optional C(link_name), optional C(capability).
    type: list
    elements: dict
    required: true
  activation_name:
    description:
      - Item name or link_name used to determine "activated" status (worker module feature).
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
      - Remove O(install_dir) when the deployment fails, but only if it was created by this run.
      - An O(install_dir) that existed before (for example an earlier deployment of the same version) is kept.
    type: bool
    default: true
author:
  - "Bodo Schulz (@bodsch) <me+ansible@bodsch.me>"
notes:
  - This is an action plugin. It delegates actual deployment work to C(bodsch.core.deploy_and_activate_remote).
  - In check mode the remote worker only probes; RV(plan) and RV(needs_update) show what would change.
"""

EXAMPLES = r"""
- name: Deploy from controller cache (remote_src=false)
  bodsch.core.deploy_and_activate:
    remote_src: false
    src_dir: "/home/bodsch/.cache/ansible/logstream_exporter/1.0.0"
    install_dir: "/usr/local/opt/logstream_exporter/1.0.0"
    link_dir: "/usr/bin"
    owner: "logstream-exporter"
    group: "logstream-exporter"
    mode: "0755"
    items:
      - name: "logstream-exporter"
        capability: "cap_net_raw+ep"

- name: Deploy from remote extracted directory (remote_src=true)
  bodsch.core.deploy_and_activate:
    remote_src: true
    src_dir: "/var/cache/ansible/logstream_exporter/1.0.0"
    install_dir: "/usr/local/opt/logstream_exporter/1.0.0"
    items:
      - name: "logstream-exporter"
"""

RETURN = r"""
changed:
  description: Whether anything changed (as reported by the remote worker module).
  type: bool
  returned: always
  sample: true
activated:
  description: Whether the activation symlink points into install_dir (worker module result).
  type: bool
  returned: always
  sample: true
needs_update:
  description: Whether changes would be required (in probe/check mode output).
  type: bool
  returned: always
  sample: false
plan:
  description:
    - Per-item plan (in probe/check mode output).
    - Maps each item name to C(copy), C(perms), C(cap) and C(link) booleans.
  type: dict
  returned: when nothing had to be changed, or in check mode
  sample: {"logstream-exporter": {"copy": false, "perms": false, "cap": false, "link": false}}
details:
  description:
    - Per-item change details (in apply output).
    - Maps each item name to C(copied), C(perms), C(cap) and C(link) booleans.
  type: dict
  returned: when changes were applied
  sample: {"logstream-exporter": {"copied": true, "perms": true, "cap": false, "link": true}}
"""
