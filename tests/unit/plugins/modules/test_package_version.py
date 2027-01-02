# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.package_version through main() for apt (python3-apt faked) and pacman.

The pacman outputs are real (Arch, pacman 7); the apt fake mirrors python3-apt's
Cache/Package/Version attributes (versions sorted newest first, installed or None).
"""

from __future__ import annotations

import importlib
import sys
import types

import pytest

from ansible.module_utils import basic

from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main

MODULE = "ansible_collections.bodsch.core.plugins.modules.package_version"


def run(**args):
    return run_module_main(importlib.import_module(MODULE), args)


@pytest.fixture
def distribution(monkeypatch):
    module = importlib.import_module(MODULE)

    def set_dist(name, like=""):
        monkeypatch.setattr(module.distro, "id", lambda: name)
        monkeypatch.setattr(module.distro, "like", lambda: like)
        monkeypatch.setattr(module.distro, "version", lambda *a, **kw: "1")
        monkeypatch.setattr(module.distro, "codename", lambda: "x")
    return set_dist


# --- apt ------------------------------------------------------------------------------


@pytest.fixture
def apt(monkeypatch, distribution):
    """packages: name -> (candidate versions newest first, installed version or None)."""
    distribution("debian")
    packages = {}
    calls = []

    class Version:
        def __init__(self, version):
            self.version = version

    class Package:
        def __init__(self, versions, installed):
            self.versions = [Version(v) for v in versions]
            self.installed = Version(installed) if installed else None
            self.is_installed = installed is not None

    class Cache:
        def update(self):
            calls.append("update")
            if packages.get("__update_error__"):
                # python3-apt raises FetchFailedException / LockFailedException (no root, no network)
                raise SystemError("E:Could not open lock file /var/lib/apt/lists/lock - open (13: Permission denied)")

        def open(self):
            pass

        def __getitem__(self, name):
            return Package(*packages[name])

    fake = types.ModuleType("apt")
    fake.cache = types.SimpleNamespace(Cache=Cache)
    monkeypatch.setitem(sys.modules, "apt", fake)
    packages["__calls__"] = calls
    return packages


@pytest.mark.parametrize("raw, full", [
    ("2:8.2+93", "8.2"),
    ("1:10.11.6-0+deb12u1", "10.11.6"),
    ("15.10-0+deb12u1", "15.10"),
    ("2.7.10", "2.7.10"),  # native package without revision
    ("10:1.2.3-1", "1.2.3"),  # two-digit epoch
])
def test_apt_version_formats(apt, raw, full):
    apt["pkg"] = ([raw], None)
    result = run(package_name="pkg")
    assert not result.failed, result.result
    assert result.result["available"]["full_version"] == full


def test_apt_installed_uses_the_installed_version(apt):
    """state=installed returned the newest candidate instead of the installed version."""
    apt["php"] = (["2:8.4+96", "2:8.2+93"], "2:8.2+93")
    available = run(package_name="php")
    installed = run(package_name="php", state="installed")
    assert available.result["available"]["full_version"] == "8.4"
    assert installed.result["available"]["full_version"] == "8.2"
    assert installed.result["available"]["platform_version"] == "8.2"


def test_apt_installed_but_not_installed(apt):
    apt["php"] = (["2:8.2+93"], None)
    result = run(package_name="php", state="installed")
    assert result.result["available"] is None and "not installed" in result.result["msg"]


def test_apt_unknown_package(apt):
    result = run(package_name="nope")
    assert result.result["available"] is None and "nope" in result.result["msg"]


def test_apt_without_python_apt(monkeypatch, distribution):
    distribution("debian")
    monkeypatch.setitem(sys.modules, "apt", None)  # import apt -> ImportError
    result = run(package_name="php")
    assert result.failed and "python3-apt" in result.result["msg"]


# --- pacman ---------------------------------------------------------------------------

SYNC = {
    "openvpn": "extra/openvpn 2.7.10-1 [Installiert]\n    An easy-to-use, robust and highly configurable VPN\n",
    "gtk3": "extra/gtk3 1:3.24.52-2 [Installiert]\n    GObject-based multi-platform GUI toolkit\n",
    "vim": "extra/gvim 9.2.1571-1\n    Vi Improved ...\n",
    "c++utilities": "extra/c++utilities 5.38.0-1\n    Common C++ classes\n",
}


@pytest.fixture
def pacman(monkeypatch, distribution):
    distribution("arch")
    calls = []

    def run_command(self, cmd, *args, **kwargs):
        calls.append(cmd)
        out = SYNC.get(cmd[-1], "")
        return (0, out, "") if out else (1, "", "")

    monkeypatch.setattr(basic.AnsibleModule, "get_bin_path", lambda self, name, *a, **kw: f"/usr/bin/{name}")
    monkeypatch.setattr(basic.AnsibleModule, "run_command", run_command)
    return calls


@pytest.mark.parametrize("name, full", [("openvpn", "2.7.10"), ("gtk3", "3.24.52"), ("c++utilities", "5.38.0")])
def test_pacman_versions(pacman, name, full):
    """gtk3 (epoch 1:) and c++utilities (regex characters in the name) crashed with None.group()."""
    result = run(package_name=name)
    assert not result.failed, result.result
    assert result.result["available"]["full_version"] == full


def test_pacman_only_similar_names_found(pacman):
    """The search for vim only finds gvim: that crashed with None.group()."""
    result = run(package_name="vim")
    assert result.result["available"] is None and "vim" in result.result["msg"]


def test_pacman_installed_uses_query(pacman):
    run(package_name="openvpn", state="installed")
    assert pacman[0][:2] == ["/usr/bin/pacman", "--query"]


def test_unsupported_distribution(distribution):
    distribution("gentoo")
    result = run(package_name="php")
    assert result.result["failed"] is True and "gentoo" in result.result["msg"]


def test_apt_installed_does_not_update_the_lists(apt):
    """Reading the installed version ran `apt-get update` (network, root) every time."""
    apt["php"] = (["2:8.2+93"], "2:8.2+93")
    run(package_name="php", state="installed")
    assert apt["__calls__"] == []


def test_apt_failed_update_uses_the_existing_lists(apt, monkeypatch):
    """A failed update (no root, no network) was reported as "package ... is not installed"."""
    warnings = []
    monkeypatch.setattr(basic.AnsibleModule, "warn", lambda self, msg: warnings.append(msg))
    apt["php"] = (["2:8.2+93"], None)
    apt["__update_error__"] = True
    result = run(package_name="php")
    assert result.result["available"]["full_version"] == "8.2"
    assert any("apt-get update" in w for w in warnings)


def test_check_mode_reads_without_refreshing(apt):
    """The module only reads, but was skipped with --check; in check mode the lists are not refreshed."""
    apt["php"] = (["2:8.2+93"], None)
    result = run(package_name="php", _ansible_check_mode=True)
    assert result.result.get("skipped") is not True
    assert result.result["available"]["full_version"] == "8.2"
    assert apt["__calls__"] == []


@pytest.mark.parametrize("name, like", [("linuxmint", "ubuntu debian"), ("raspbian", "debian")])
def test_debian_derivatives_use_apt(apt, distribution, name, like):
    """Only debian/ubuntu were known: Linux Mint or Raspbian failed as "unsupported distribution"."""
    distribution(name, like)
    apt["php"] = (["2:8.2+93"], None)
    result = run(package_name="php")
    assert not result.failed, result.result
    assert result.result["available"]["full_version"] == "8.2"


def test_arch_derivatives_use_pacman(pacman, distribution):
    distribution("manjaro", "arch")
    result = run(package_name="openvpn")
    assert not result.failed and result.result["available"]["full_version"] == "2.7.10"


def test_unknown_like_is_still_unsupported(distribution):
    distribution("gentoo", "")
    assert run(package_name="php").failed
