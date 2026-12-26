# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.openvpn: argument contract and binary lookup per state.

Certificate inlining and the genkey syntax are covered in test_openvpn_certificates.py.
get_bin_path behaves like the real one for a missing required binary: fail_json.
"""

from __future__ import annotations

import importlib

import pytest

from ansible.module_utils import basic

from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main

MODULE = "ansible_collections.bodsch.core.plugins.modules.openvpn"


@pytest.fixture
def only(monkeypatch, tmp_path):
    """Install only the given binaries; record commands."""
    installed = set()
    commands = []

    def get_bin_path(self, name, required=False, opt_dirs=None):
        if name in installed:
            return f"/usr/bin/{name}"
        if required:
            self.fail_json(msg=f"Failed to find required executable \"{name}\"")
        return None

    def run_command(self, cmd, *args, **kwargs):
        commands.append(cmd)
        return 0, "", ""

    monkeypatch.setattr(basic.AnsibleModule, "get_bin_path", get_bin_path)
    monkeypatch.setattr(basic.AnsibleModule, "run_command", run_command)
    monkeypatch.chdir(tmp_path)

    def install(*names):
        installed.update(names)
        return commands

    return install


def run(**args):
    return run_module_main(importlib.import_module(MODULE), args)


def test_genkey_needs_no_easyrsa(only, tmp_path):
    """Both binaries were required for every state: genkey failed on a host without easy-rsa."""
    commands = only("openvpn")
    secret = tmp_path / "ta.key"
    secret.write_text("")

    result = run(state="genkey", secret=str(secret))

    assert not result.failed, result.result
    assert commands[0][0] == "/usr/bin/openvpn"


def test_create_user_needs_no_openvpn(only, tmp_path):
    only("easyrsa")
    (tmp_path / "pki" / "reqs").mkdir(parents=True)
    (tmp_path / "pki" / "reqs" / "alice.req").write_text("req")

    result = run(state="create_user", username="alice", destination_directory=str(tmp_path), chdir=str(tmp_path))

    assert not result.failed, result.result
    assert result.result["message"] == "cert req for user alice exists"


def test_create_user_needs_no_secret(only, tmp_path):
    """`secret` is only used by genkey; create_user needed a dummy like /dev/null."""
    only("easyrsa")
    result = run(state="create_user", username="bob", destination_directory=str(tmp_path), chdir=str(tmp_path),
                 creates=str(tmp_path))
    assert not result.failed, result.result


@pytest.mark.parametrize("args, missing", [
    ({"state": "genkey"}, "secret"),
    ({"state": "create_user", "destination_directory": "/tmp"}, "username"),
    ({"state": "create_user", "username": "alice"}, "destination_directory"),
])
def test_required_options_per_state(only, args, missing):
    """Without destination_directory create_user ended in a TypeError from os.path.join(None, ...)."""
    only("openvpn", "easyrsa")
    result = run(**args)
    assert result.failed and missing in result.result["msg"]


def test_genkey_keeps_an_existing_key(only, tmp_path):
    """Without `creates` every run generated a new ta.key, which locks out all clients."""
    commands = only("openvpn")
    secret = tmp_path / "ta.key"
    secret.write_text("-----BEGIN OpenVPN Static key V1-----\n")

    result = run(state="genkey", secret=str(secret))

    assert result.result["changed"] is False and commands == []
    assert secret.read_text().startswith("-----BEGIN OpenVPN Static key V1-----")


def test_genkey_force_regenerates(only, tmp_path):
    commands = only("openvpn")
    secret = tmp_path / "ta.key"
    secret.write_text("old")
    result = run(state="genkey", secret=str(secret), force=True)
    assert result.result["changed"] is True and commands[0][:2] == ["/usr/bin/openvpn", "--genkey"]
