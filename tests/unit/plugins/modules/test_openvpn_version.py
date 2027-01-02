# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.openvpn_version through main(); `openvpn --version` output is faked."""

from __future__ import annotations

import importlib

import pytest

from ansible.module_utils import basic

from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main

MODULE = "ansible_collections.bodsch.core.plugins.modules.openvpn_version"

# first lines of real outputs (Arch 2.7.10, Debian 12 2.6.3)
ARCH = ("OpenVPN 2.7.10 [git:makepkg/fa51f369c5180627+] x86_64-pc-linux-gnu [SSL (OpenSSL)] [LZO] [LZ4]\n"
        "library versions: OpenSSL 4.1.1 1 Dec 2026, LZO 2.10\n")
DEBIAN = "OpenVPN 2.6.3 x86_64-pc-linux-gnu [SSL (OpenSSL)] [LZO] [LZ4] [EPOLL] [PKCS11] [MH/PKTINFO] [AEAD] [DCO]\n"


@pytest.fixture
def openvpn(monkeypatch):
    output = {"out": ARCH}
    monkeypatch.setattr(basic.AnsibleModule, "get_bin_path", lambda self, name, *a, **kw: f"/usr/sbin/{name}")
    monkeypatch.setattr(basic.AnsibleModule, "run_command", lambda self, cmd, *a, **kw: (0, output["out"], ""))
    return output


def run(**args):
    return run_module_main(importlib.import_module(MODULE), args)


@pytest.mark.parametrize("out, version", [(ARCH, "2.7.10"), (DEBIAN, "2.6.3")])
def test_version_is_parsed(openvpn, out, version):
    openvpn["out"] = out
    result = run()
    assert not result.failed
    assert result.result["version"] == version and result.result["failed"] is False
    assert result.result["stdout_lines"][0].startswith("OpenVPN ")


def test_unparsable_output_says_why(openvpn):
    """failed=true without msg made Ansible report "Module failed: Unknown error."."""
    openvpn["out"] = "something else\n"
    result = run()
    assert result.result["failed"] is True and result.result["version"] == "unknown"
    assert "openvpn --version" in result.result["msg"]


def test_runs_in_check_mode(openvpn):
    """Read-only, but declared without check mode support: skipped with --check."""
    result = run(_ansible_check_mode=True)
    assert result.result.get("skipped") is not True
    assert result.result["version"] == "2.7.10"


@pytest.mark.parametrize("first_line, version", [
    ("OpenVPN 2.7_rc2 x86_64-pc-linux-gnu [SSL (OpenSSL)]", "2.7_rc2"),
    ("OpenVPN 2.7_beta1 [git:master/1234abcd] x86_64-pc-linux-gnu", "2.7_beta1"),
    ("OpenVPN 2.6_git [git:master/5f1e2d3c] x86_64-pc-linux-gnu", "2.6_git"),
])
def test_prerelease_versions(openvpn, first_line, version):
    """Release candidates and git builds have no .Z part: the module failed with version=unknown."""
    openvpn["out"] = first_line + "\n"
    result = run()
    assert not result.failed, result.result
    assert result.result["version"] == version
