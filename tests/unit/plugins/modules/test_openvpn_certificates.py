# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.openvpn (state=create_user) and bodsch.core.openvpn_ovpn (state=present)

Both read the client certificate from the Easy-RSA PKI and inline it into an .ovpn file.
A broken or empty certificate file must end in fail_json with the file name, not in
print() + sys.exit(1) (Ansible then only reports "MODULE FAILURE") or an IndexError.

Only the transport is replaced: get_bin_path (openvpn/easyrsa are not installed here)
and run_command (Easy-RSA). The PKI files are real files in a temp directory.
"""

from __future__ import annotations

import importlib

import pytest

from ansible.module_utils import basic

from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main

CERT = "-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n"

BROKEN = {
    "unterminated": "-----BEGIN CERTIFICATE-----\nMIIB\n",
    "end_without_begin": "MIIB\n-----END CERTIFICATE-----\n",
    "double_begin": "-----BEGIN CERTIFICATE-----\n-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n",
    "no_certificate": "Certificate:\n    Data: ...\n",
}


@pytest.fixture
def pki(tmp_path, monkeypatch):
    """Easy-RSA working directory with a key for user alice; returns a cert writer."""
    (tmp_path / "pki" / "private").mkdir(parents=True)
    (tmp_path / "pki" / "issued").mkdir(parents=True)
    (tmp_path / "pki" / "private" / "alice.key").write_text("KEY\n")
    (tmp_path / "out").mkdir()

    monkeypatch.setattr(basic.AnsibleModule, "get_bin_path", lambda self, name, *a, **kw: f"/usr/bin/{name}")
    monkeypatch.setattr(basic.AnsibleModule, "run_command", lambda self, cmd, *a, **kw: (0, "", ""))
    monkeypatch.chdir(tmp_path)

    def write_cert(content):
        (tmp_path / "pki" / "issued" / "alice.crt").write_text(content)

    return tmp_path, write_cert


def _run(name, tmp_path):
    module = importlib.import_module(f"ansible_collections.bodsch.core.plugins.modules.{name}")
    if name == "openvpn":
        args = {"state": "create_user", "secret": "/dev/null", "username": "alice",
                "destination_directory": str(tmp_path / "out"), "chdir": str(tmp_path)}
    else:
        args = {"state": "present", "username": "alice",
                "destination_directory": str(tmp_path / "out"), "chdir": str(tmp_path)}
    return run_module_main(module, args)


@pytest.mark.parametrize("name", ["openvpn", "openvpn_ovpn"])
@pytest.mark.parametrize("case", sorted(BROKEN))
def test_broken_certificate_fails_with_file_name(pki, name, case):
    tmp_path, write_cert = pki
    write_cert(BROKEN[case])

    result = _run(name, tmp_path)

    assert result.failed
    assert "alice.crt" in result.result["msg"]
    assert not list((tmp_path / "out").iterdir()), "nothing may be written"


@pytest.mark.parametrize("name", ["openvpn", "openvpn_ovpn"])
def test_valid_certificate_is_inlined(pki, monkeypatch, name):
    """The good path still works: the first certificate ends up in the .ovpn file."""
    tmp_path, write_cert = pki
    write_cert("Certificate:\n    Data: ...\n" + CERT)
    template = tmp_path / "client.ovpn.template"
    template.write_text("<key>\n{{ key }}\n</key>\n<cert>\n{{ cert }}\n</cert>\n")

    module = importlib.import_module(f"ansible_collections.bodsch.core.plugins.modules.{name}")
    real_open = open

    def fake_open(path, *args, **kwargs):  # the template path is fixed in the modules
        if path == "/etc/openvpn/client.ovpn.template":
            path = str(template)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(module, "open", fake_open, raising=False)

    result = _run(name, tmp_path)

    assert not result.failed, result.result
    ovpn = (tmp_path / "out" / "alice.ovpn").read_text()
    assert "<cert>\n" + CERT.rstrip("\n") + "\n</cert>" in ovpn
    assert "KEY" in ovpn


@pytest.mark.parametrize(
    "dist_id, version, expected",
    [
        ("debian", "12", ["/usr/bin/openvpn", "--genkey", "secret"]),
        ("ubuntu", "24.04", ["/usr/bin/openvpn", "--genkey", "secret"]),
        ("ubuntu", "20.04", ["/usr/bin/openvpn", "--genkey", "--secret"]),  # OpenVPN 2.5.5
    ],
)
def test_genkey_command(tmp_path, monkeypatch, dist_id, version, expected):
    """genkey picks the syntax by distribution without the deprecated distro.linux_distribution()."""
    module = importlib.import_module("ansible_collections.bodsch.core.plugins.modules.openvpn")
    commands = []

    def run_command(self, cmd, *args, **kwargs):
        commands.append(cmd)
        return 0, "", ""

    def deprecated(*args, **kwargs):
        raise AssertionError("distro.linux_distribution() is deprecated")

    monkeypatch.setattr(basic.AnsibleModule, "get_bin_path", lambda self, name, *a, **kw: f"/usr/bin/{name}")
    monkeypatch.setattr(basic.AnsibleModule, "run_command", run_command)
    monkeypatch.setattr(module.distro, "linux_distribution", deprecated, raising=False)
    monkeypatch.setattr(module.distro, "id", lambda: dist_id)
    monkeypatch.setattr(module.distro, "version", lambda *a, **kw: version)

    secret = tmp_path / "ta.key"
    secret.write_text("")
    result = run_module_main(module, {"state": "genkey", "secret": str(secret)})

    assert not result.failed, result.result
    assert commands == [expected + [str(secret)]]
    assert oct(secret.stat().st_mode & 0o777) == "0o600"
