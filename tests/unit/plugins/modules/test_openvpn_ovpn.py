# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.openvpn_ovpn through main() with a temp PKI and a temp template.

Certificate parsing is covered in test_openvpn_certificates.py. No binary is needed:
the module only reads PKI files; get_bin_path fails like the real one for missing tools.
"""

from __future__ import annotations

import importlib
import os
import stat

import pytest

from ansible.module_utils import basic

from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main

MODULE = "ansible_collections.bodsch.core.plugins.modules.openvpn_ovpn"
CERT = "-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n"


@pytest.fixture
def pki(tmp_path, monkeypatch):
    (tmp_path / "pki" / "private").mkdir(parents=True)
    (tmp_path / "pki" / "issued").mkdir(parents=True)
    (tmp_path / "pki" / "private" / "alice.key").write_text("KEY\n")
    (tmp_path / "pki" / "issued" / "alice.crt").write_text(CERT)
    (tmp_path / "out").mkdir()
    template = tmp_path / "client.ovpn.template"
    template.write_text("<key>\n{{ key }}\n</key>\n<cert>\n{{ cert }}\n</cert>\n")

    def get_bin_path(self, name, required=False, opt_dirs=None):
        if required:
            self.fail_json(msg=f"Failed to find required executable \"{name}\"")
        return None

    module = importlib.import_module(MODULE)
    real_open = open

    def fake_open(path, *args, **kwargs):  # the template path is fixed in the module
        if path == "/etc/openvpn/client.ovpn.template":
            path = str(template)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(basic.AnsibleModule, "get_bin_path", get_bin_path)
    monkeypatch.setattr(module, "open", fake_open, raising=False)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def run(tmp_path, **args):
    values = {"username": "alice", "destination_directory": str(tmp_path / "out"), "chdir": str(tmp_path)}
    values.update(args)
    return run_module_main(importlib.import_module(MODULE), values)


def test_present_without_openvpn_or_easyrsa_installed(pki):
    """Both binaries were required but never used: the module failed on a host without them."""
    first = run(pki)
    second = run(pki)

    assert not first.failed, first.result
    assert first.result["changed"] is True and second.result["changed"] is False
    ovpn = pki / "out" / "alice.ovpn"
    assert "KEY" in ovpn.read_text()
    assert stat.S_IMODE(os.stat(ovpn).st_mode) == 0o600


def test_ovpn_is_never_readable_by_others(pki):
    """The file holds the private key; it was created with the umask mode and chmod'ed afterwards."""
    old = os.umask(0)
    try:
        created_modes = []
        real_open = os.open

        def spy_open(path, flags, mode=0o777, *args, **kwargs):
            if str(path).endswith("alice.ovpn"):
                created_modes.append(mode)
            return real_open(path, flags, mode, *args, **kwargs)

        os.open = spy_open
        try:
            run(pki)
        finally:
            os.open = real_open
    finally:
        os.umask(old)
    assert created_modes == [0o600]


def test_absent_then_unchanged(pki):
    """state=absent reported changed=true on every run."""
    run(pki)
    first = run(pki, state="absent")
    second = run(pki, state="absent")

    assert first.result["changed"] is True and second.result["changed"] is False
    assert os.listdir(pki / "out") == []


def test_absent_removes_files_and_marker(pki):
    """With an existing `creates` marker state=absent returned early and removed nothing."""
    marker = pki / "alice.created"
    run(pki, creates=str(marker))
    marker.write_text("x")

    result = run(pki, state="absent", creates=str(marker))

    assert result.result["changed"] is True
    assert os.listdir(pki / "out") == [] and not marker.exists()


def test_force_rewrites(pki):
    run(pki)
    (pki / "pki" / "private" / "alice.key").write_text("NEW KEY\n")
    result = run(pki, force=True)
    assert result.result["changed"] is True
    assert "NEW KEY" in (pki / "out" / "alice.ovpn").read_text()


def test_missing_key_is_reported(pki):
    os.remove(pki / "pki" / "private" / "alice.key")
    result = run(pki)
    assert result.result["failed"] is True and "alice" in result.result["message"]


@pytest.mark.parametrize("name", ["../alice", "a/b", "..", "."])
def test_unsafe_username_is_rejected(pki, name):
    result = run(pki, username=name, state="absent")
    assert result.failed and "username" in result.result["msg"]


def test_renewed_certificate_rewrites_the_file(pki):
    """An existing .ovpn was never touched again: after a renewal clients kept the old certificate."""
    run(pki)
    renewed = CERT.replace("MIIB", "MIIC")
    (pki / "pki" / "issued" / "alice.crt").write_text(renewed)

    result = run(pki)

    assert result.result["changed"] is True
    assert "MIIC" in (pki / "out" / "alice.ovpn").read_text()
    assert run(pki).result["changed"] is False


def test_changed_template_and_manual_edits_are_corrected(pki):
    run(pki)
    (pki / "client.ovpn.template").write_text("remote vpn.example.com\n<key>\n{{ key }}\n</key>\n")
    assert run(pki).result["changed"] is True
    ovpn = pki / "out" / "alice.ovpn"
    assert ovpn.read_text().startswith("remote vpn.example.com")

    ovpn.write_text("edited")
    assert run(pki).result["changed"] is True and ovpn.read_text().startswith("remote")


def test_template_option(pki):
    """The template path was fixed to /etc/openvpn/client.ovpn.template."""
    own = pki / "own.template"
    own.write_text("# own\n<key>\n{{ key }}\n</key>\n")
    result = run(pki, template=str(own))
    assert result.result["changed"] is True
    assert (pki / "out" / "alice.ovpn").read_text().startswith("# own")


def test_missing_template_is_reported(pki):
    result = run(pki, template=str(pki / "missing.template"))
    assert result.failed and "missing.template" in result.result["msg"]
