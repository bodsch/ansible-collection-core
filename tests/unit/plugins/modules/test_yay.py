# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.yay through main(); pacman and yay are faked with real output formats.

    pacman --query sh openvpn nosuchpkg   -> stdout "bash 5.3.20-1\nopenvpn 2.7.10-1", rc 1
    pacman --deptest sh openvpn nosuchpkg -> stdout "nosuchpkg", rc 127
    yay --query --upgrades                -> "xsd 4.2.0-2 -> 4.2.0-3 [12h55m]"
"""

from __future__ import annotations

import importlib
import os

import pytest

from ansible.module_utils import basic

from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main

MODULE = "ansible_collections.bodsch.core.plugins.modules.yay"

# installed package name -> version; provides map a virtual name to the package
INSTALLED = {"bash": "5.3.20-1", "openvpn": "2.7.10-1", "xsd": "4.2.0-2"}
PROVIDES = {"sh": "bash"}
# pacman --sync --groups: group -> members (all installed for "xorg-apps")
GROUPS = {"xorg-apps": ["bash", "openvpn"], "gnome": ["bash", "gnome-shell"]}
UPGRADES = "xsd 4.2.0-2 -> 4.2.0-3 [12h55m]\nmakemkv 2.0.0-1 -> 2.1.0-3 [5d13h]\n"


@pytest.fixture
def system(monkeypatch):
    calls = []
    monkeypatch.setattr(os, "geteuid", lambda: 1000)

    def run_command(self, cmd, *args, **kwargs):
        calls.append(cmd)
        prog, op, rest = os.path.basename(cmd[0]), cmd[1], cmd[2:]
        if prog == "pacman" and op == "--query":
            found = [PROVIDES.get(n, n) for n in rest if PROVIDES.get(n, n) in INSTALLED]
            out = "".join(f"{n} {INSTALLED[n]}\n" for n in found)
            return (0 if len(found) == len(rest) else 1), out, ""
        if prog == "pacman" and op == "--deptest":
            missing = [n for n in rest if PROVIDES.get(n, n) not in INSTALLED]
            return (127 if missing else 0), "".join(f"{n}\n" for n in missing), ""
        if prog == "pacman" and cmd[1:3] == ["--sync", "--groups"]:
            out = "".join(f"{g} {m}\n" for g in cmd[3:] for m in GROUPS.get(g, []))
            return (0 if all(g in GROUPS for g in cmd[3:]) else 1), out, ""
        if prog == "yay" and cmd[1:3] == ["--query", "--upgrades"]:
            return 0, UPGRADES, ""
        return 0, "", ""

    monkeypatch.setattr(basic.AnsibleModule, "get_bin_path", lambda self, name, *a, **kw: f"/usr/bin/{name}")
    monkeypatch.setattr(basic.AnsibleModule, "run_command", run_command)
    return calls


def run(**args):
    return run_module_main(importlib.import_module(MODULE), args).result


def changes(calls):
    return [c for c in calls if c[0].endswith("/yay") and c[1] in ("--sync", "--remove")]


def test_present_installs_only_missing(system):
    result = run(name=["openvpn", "visual-studio-code-bin"])
    assert result["changed"] is True and result["packages"] == ["visual-studio-code-bin"]
    assert changes(system) == [["/usr/bin/yay", "--sync", "--noconfirm", "--needed", "visual-studio-code-bin"]]


def test_present_with_a_provided_name_is_unchanged(system):
    """`pacman --query sh` prints "bash ...": sh counted as missing and every run reported changed."""
    result = run(name=["sh", "openvpn"])
    assert result["changed"] is False and changes(system) == []


def test_latest_upgrades_only_requested(system):
    result = run(name=["xsd", "openvpn"], state="latest")
    assert result["packages"] == ["xsd"]


def test_absent(system):
    result = run(name=["openvpn", "nosuchpkg"], state="absent")
    assert result["changed"] is True and result["packages"] == ["openvpn"]
    # no --cascade: packages that depend on openvpn must not be removed silently
    assert changes(system)[0] == ["/usr/bin/yay", "--remove", "--recursive", "--noconfirm", "openvpn"]


def test_absent_not_installed(system):
    result = run(name=["nosuchpkg"], state="absent")
    assert result["changed"] is False and changes(system) == []


def test_install_error(system, monkeypatch):
    real = basic.AnsibleModule.run_command

    def failing(self, cmd, *args, **kwargs):
        if cmd[1] == "--sync":
            return 1, "", "error: target not found: nosuchpkg"
        return real(self, cmd, *args, **kwargs)

    monkeypatch.setattr(basic.AnsibleModule, "run_command", failing)
    result = run(name=["nosuchpkg"])
    assert result["failed"] is True and "target not found" in result["msg"]


def test_root_is_rejected_before_running_yay(system, monkeypatch):
    """yay refuses root; the module should say so instead of passing yay's error through."""
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    result = run_module_main(importlib.import_module(MODULE), {"name": ["openvpn"]})
    assert result.failed and "root" in result.result["msg"]
    assert system == []


def test_installed_group_is_unchanged(system):
    """`pacman --deptest xorg-apps` reports a group as missing: every run installed it again."""
    result = run(name=["xorg-apps"])
    assert result["changed"] is False and changes(system) == []


def test_group_with_missing_members_is_installed(system):
    result = run(name=["gnome"])
    assert result["changed"] is True and result["packages"] == ["gnome"]


@pytest.mark.parametrize("state", ["present", "latest", "absent"])
def test_sync_databases_are_never_refreshed(system, state):
    """Documented: no --refresh. A refresh without a full upgrade is a partial upgrade,
    the one thing Arch documents as unsupported: a later install then links against
    libraries newer than the installed system and breaks it."""
    run(name=["xsd", "visual-studio-code-bin", "openvpn"], state=state)
    forbidden = {"--refresh", "-y", "-yy", "--sysupgrade", "-u"}
    for cmd in system:
        flags = set(cmd[1:])
        assert not flags & forbidden, f"{cmd} refreshes or upgrades the system"
        assert not any(f.startswith("-S") and ("y" in f or "u" in f) for f in flags), cmd
