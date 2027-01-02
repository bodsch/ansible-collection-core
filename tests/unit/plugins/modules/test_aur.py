# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.aur: version comparison, install paths and removal.

Faked are only the transports: run_command (pacman, git, makepkg, sudo) and open_url
(AUR RPC and tarball). The fake `git clone` creates the checkout with the given
PKGBUILD/.SRCINFO, so the module reads real files.
"""

from __future__ import annotations

import io
import json
import os
import tarfile

import pytest

from ansible_collections.bodsch.core.plugins.modules import aur as aur_module
from ansible_collections.bodsch.core.plugins.modules.aur import Aur

from ansible_collections.bodsch.core.tests.unit.helpers import FakeModule


def srcinfo(pkgver="1.0", pkgrel="1", epoch=None):
    lines = ["pkgbase = foo", f"\tpkgver = {pkgver}"]
    if pkgrel is not None:
        lines.append(f"\tpkgrel = {pkgrel}")
    if epoch:
        lines.append(f"\tepoch = {epoch}")
    return "\n".join(lines + ["", "pkgname = foo", ""])


class AurModule(FakeModule):
    """pacman knows the packages in `installed` (name -> full version)."""

    def __init__(self, params, home, installed=None, upstream=None):
        super().__init__(dict({"state": "present", "repository": None, "extra_args": None}, **params))
        self.home = home
        self.installed = dict(installed or {})
        self.upstream = upstream if upstream is not None else srcinfo()
        self.clone_rc = (0, "", "")

    def run_command(self, cmd, check_rc=False, **kwargs):
        self.commands.append(cmd)
        tool = os.path.basename(cmd[0])
        if tool == "pacman" and cmd[1] == "--query":
            version = self.installed.get(cmd[2])
            return (0, f"{cmd[2]} {version}\n", "") if version else (1, "", f"error: package '{cmd[2]}' was not found")
        if tool == "git" and cmd[1] == "clone":
            if self.clone_rc[0] == 0:
                checkout = os.path.join(os.getcwd(), cmd[3])
                os.makedirs(os.path.join(checkout, ".git"))
                with open(os.path.join(checkout, "PKGBUILD"), "w") as f:
                    f.write("pkgname=foo\npkgver=0.0\npkgrel=0\n")  # .SRCINFO wins
                with open(os.path.join(checkout, ".SRCINFO"), "w") as f:
                    f.write(self.upstream)
            return self.clone_rc
        if tool == "makepkg":
            self.makepkg_cwd = os.getcwd()
            return 0, "==> Finished making: foo", ""
        if tool == "sudo":
            self.installed.pop(cmd[-1], None)
            return 0, "", ""
        return 0, "", ""


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(aur_module.Path, "home", staticmethod(lambda: tmp_path))
    return tmp_path


def makepkg_runs(module):
    return [c for c in module.commands if os.path.basename(c[0]) == "makepkg"]


def run(home, installed=None, upstream=None, **params):
    module = AurModule(dict({"name": "foo", "repository": "https://aur.archlinux.org/foo.git"}, **params), home, installed, upstream)
    return module, Aur(module).run()


# --- repository install ---------------------------------------------------------------


def test_install_when_missing(home):
    module, result = run(home, extra_args=["--nocheck"])
    assert result == {"failed": False, "changed": True, "msg": "Package foo successfully installed."}
    assert makepkg_runs(module) == [["/usr/bin/makepkg", "--syncdeps", "--install", "--noconfirm", "--needed", "--clean", "--nocheck"]]
    assert module.makepkg_cwd == str(home / "foo")


def test_same_version_is_unchanged(home):
    module, result = run(home, installed={"foo": "1.0-1"})
    assert result["changed"] is False and result["msg"] == "Version 1.0-1 is already installed."
    assert makepkg_runs(module) == []


def test_pkgrel_bump_rebuilds(home):
    module, result = run(home, installed={"foo": "1.0-1"}, upstream=srcinfo(pkgrel="2"))
    assert result["changed"] is True and len(makepkg_runs(module)) == 1


def test_epoch_is_compared(home):
    _module, same = run(home, installed={"foo": "2:1.0-1"}, upstream=srcinfo(epoch="2"))
    assert same["changed"] is False
    module, other = run(home / "x", installed={"foo": "1:1.0-1"}, upstream=srcinfo(epoch="2"))
    assert other["changed"] is True


def test_missing_upstream_pkgrel_compares_pkgver_only(home):
    """Without a parsable pkgrel the full versions '1.0-1' and '1.0' never matched: rebuild on every run."""
    module, result = run(home, installed={"foo": "1.0-1"}, upstream=srcinfo(pkgrel=None))
    assert result["changed"] is False, result
    assert makepkg_runs(module) == []


VCS_PKGBUILD = """pkgname=foo-git
pkgver=1.0.r3.gabc123
pkgrel=1
pkgver() {
  cd "$pkgname"
  git describe --long --tags | sed 's/-/.r/;s/-/./'
}
"""


def test_installed_vcs_package_is_not_rebuilt(home):
    """pkgver() sets the real version at build time; the static pkgver in PKGBUILD/.SRCINFO
    is older, so an installed *-git package was rebuilt on every run."""
    checkout = home / "foo"
    (checkout / ".git").mkdir(parents=True)
    (checkout / "PKGBUILD").write_text(VCS_PKGBUILD)
    (checkout / ".SRCINFO").write_text(srcinfo(pkgver="1.0.r3.gabc123"))

    module = AurModule({"name": "foo", "repository": "https://aur.archlinux.org/foo-git.git"}, home,
                       {"foo": "1.0.r17.g9f8e7d6-1"})
    result = Aur(module).run()

    assert result["changed"] is False and makepkg_runs(module) == []
    assert "pkgver()" in result["msg"]


def test_missing_vcs_package_is_built(home):
    checkout = home / "foo"
    (checkout / ".git").mkdir(parents=True)
    (checkout / "PKGBUILD").write_text(VCS_PKGBUILD)
    (checkout / ".SRCINFO").write_text(srcinfo(pkgver="1.0.r3.gabc123"))
    module = AurModule({"name": "foo", "repository": "https://aur.archlinux.org/foo-git.git"}, home)
    result = Aur(module).run()
    assert result["changed"] is True and len(makepkg_runs(module)) == 1


def test_existing_checkout_is_pulled(home):
    module, _result = run(home)
    module2 = AurModule({"name": "foo", "repository": "https://aur.archlinux.org/foo.git"}, home, {"foo": "1.0-1"})
    result = Aur(module2).run()
    assert [c[1] for c in module2.commands if c[0].endswith("git")] == ["pull"]
    assert result["changed"] is False


def test_git_clone_error_keeps_stderr(home):
    module = AurModule({"name": "foo", "repository": "https://example.invalid/foo.git"}, home)
    module.clone_rc = (128, "", "fatal: unable to access 'https://example.invalid/foo.git/'")
    result = Aur(module).run()
    assert result["failed"] is True
    assert "git clone" in result["msg"] and "unable to access" in result["msg"]


# --- removal --------------------------------------------------------------------------


def test_absent_removes_installed_package(home):
    module, result = run(home, installed={"foo": "1.0-1"}, state="absent")
    assert result["changed"] is True
    # no --cascade: packages that depend on foo must not be removed silently
    assert module.commands[-1] == ["/usr/bin/sudo", "/usr/bin/pacman", "--remove", "--recursive", "--noconfirm", "foo"]


def test_absent_when_not_installed(home):
    module, result = run(home, state="absent")
    assert result["changed"] is False
    assert not any(c[0].endswith("sudo") for c in module.commands)


# --- AUR tarball fallback --------------------------------------------------------------


def tarball(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


@pytest.fixture
def aur_web(monkeypatch):
    served = {}

    def open_url(url, *args, **kwargs):
        if "/rpc/" in url:
            return io.BytesIO(json.dumps(served["rpc"]).encode())
        return io.BytesIO(served["tar"])

    monkeypatch.setattr(aur_module, "open_url", open_url)
    served["rpc"] = {"resultcount": 1, "results": [{"URLPath": "/cgit/aur.git/snapshot/foo.tar.gz"}]}
    return served


def test_tarball_install_and_unchanged(home, aur_web):
    aur_web["tar"] = tarball({"foo/PKGBUILD": b"pkgname=foo\n", "foo/.SRCINFO": srcinfo().encode()})

    module, result = run(home, repository=None)
    assert result["changed"] is True and len(makepkg_runs(module)) == 1

    module, result = run(home, installed={"foo": "1.0-1"}, repository=None)
    assert result == {"failed": False, "changed": False, "msg": "Version 1.0-1 is already installed."}


def test_tarball_path_traversal_is_blocked(home, aur_web):
    aur_web["tar"] = tarball({"../evil": b"x", "foo/PKGBUILD": b"pkgname=foo\n"})
    module, result = run(home, repository=None)
    assert result["failed"] is True and "path traversal" in result["msg"]
    assert makepkg_runs(module) == []
    assert not os.path.exists(os.path.join(os.path.dirname(str(home)), "evil"))


def test_tarball_unknown_package(home, aur_web):
    aur_web["rpc"] = {"resultcount": 0, "results": []}
    _module, result = run(home, repository=None)
    assert result == {"failed": True, "msg": "Package 'foo' not found on AUR."}
