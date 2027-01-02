#!/usr/bin/python
# -*- coding: utf-8 -*-

# (c) 2023-2026, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

from __future__ import absolute_import, print_function

import json
import os
import re
import tarfile
import tempfile
import urllib.parse
from contextlib import contextmanager
from pathlib import Path
from typing import (
    Any,
    Dict,
    Iterator,
    List,
    Mapping,
    Optional,
    Protocol,
    Sequence,
    Tuple,
)

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.bodsch.core.plugins.module_utils.module_results import finish
from ansible.module_utils.urls import open_url

__metaclass__ = type

# ---------------------------------------------------------------------------------------

DOCUMENTATION = r"""
module: aur
version_added: "0.9.0"
author: "Bodo Schulz (@bodsch) <me+ansible@bodsch.me>"

short_description: Install or remove Arch Linux packages from the AUR
description:
  - Manage packages from the Arch User Repository (AUR).
  - Packages can be installed either from a Git repository containing a C(PKGBUILD)
    or, if no repository is provided, by resolving package metadata through the
    AUR RPC API and downloading the source tarball.
  - The module builds and installs packages with C(makepkg).
  - Idempotency is implemented by comparing the currently installed package version
    with the upstream version from C(.SRCINFO) or C(PKGBUILD).
  - Package removal is performed with C(pacman).

options:
  state:
    description:
      - Define whether the package should be installed or removed.
    type: str
    choices:
      - present
      - absent
    default: present

  name:
    description:
      - Name of the package to manage.
      - This value is also used as the local directory name when a Git repository
        is cloned into the current build user's home directory.
    type: str
    required: true

  repository:
    description:
      - Git repository URL containing the package sources and C(PKGBUILD).
      - When omitted, the module queries the AUR RPC API and downloads the package
        source tarball instead.
      - Repository-based installation is the preferred mode.
    type: str
    required: false

  extra_args:
    description:
      - Additional arguments passed to C(makepkg).
      - Useful for flags such as C(--skippgpcheck) or C(--nocheck).
    type: list
    elements: str
    required: false
    version_added: "2.2.0"

notes:
  - This module does not support check mode.
  - An installed VCS package (PKGBUILD with a C(pkgver()) function, e.g. C(*-git)) is not rebuilt
    automatically; remove it first (or use an AUR helper) to update it.
  - The install path is intended to run as a non-root build user, for example via
    C(become_user).
  - The build user must have the required tooling available, including permission
    to build and install packages with C(makepkg).
  - Package removal internally uses C(sudo pacman --remove --recursive --noconfirm). Dependencies
    no longer needed are removed too, packages that depend on the removed one are not. If there
    are any, the removal fails and pacman names them.
  - When C(repository) is used, the repository is cloned into C($HOME/<name>) of
    the effective remote user and updated using C(git pull).
  - The module compares installed and upstream versions to avoid unnecessary rebuilds.
    Full versions including C(pkgrel) are preferred when available.

requirements:
  - pacman
  - makepkg
  - sudo
  - git

attributes:
  check_mode:
    description: Can run in check_mode and return changed status prediction without modifying target.
    support: none
  diff_mode:
    description: Will return details on what has changed (or possibly needs changing in check_mode), when in diff mode.
    support: none
  platform:
    description: Target OS/families that can be operated against.
    support: full
    platforms: archlinux
"""

EXAMPLES = r"""
- name: Install package from an AUR Git repository
  become: true
  become_user: aur_builder
  bodsch.core.aur:
    name: yay
    state: present
    repository: https://aur.archlinux.org/yay.git

- name: Install package from an AUR Git repository with additional makepkg flags
  become: true
  become_user: aur_builder
  bodsch.core.aur:
    name: php-pear
    state: present
    repository: https://aur.archlinux.org/php-pear.git
    extra_args:
      - --skippgpcheck
      - --nocheck

- name: Install package from the AUR tarball fallback
  become: true
  become_user: aur_builder
  bodsch.core.aur:
    name: yay
    state: present

- name: Remove an installed AUR package
  become: true
  bodsch.core.aur:
    name: yay
    state: absent
"""

RETURN = r"""
changed:
  description:
    - Indicates whether the module changed the target system.
    - Returned as C(true) when a package was installed, rebuilt, or removed.
    - Returned as C(false) when the requested state was already satisfied.
  returned: always
  type: bool
  sample: false

failed:
  description:
    - Indicates whether the module execution failed.
  returned: always
  type: bool
  sample: false

msg:
  description:
    - Human-readable result message.
    - Contains either a success message, an idempotency message, or an error description.
  returned: always
  type: str
  sample: Version 1.2.3-1 is already installed.
"""

# ---------------------------------------------------------------------------------------


class AnsibleModuleLike(Protocol):
    """Minimal typing surface for the Ansible module used by this helper."""

    params: Mapping[str, Any]

    def get_bin_path(self, arg: str, required: bool = False) -> Optional[str]:
        """
        Return the absolute path to an executable.

        Args:
            arg: Program name to look up in PATH.
            required: If True, the module typically fails when the binary is not found.

        Returns:
            Absolute path to the executable, or None if not found and not required.
        """

    def run_command(
        self, args: Sequence[str], check_rc: bool = True
    ) -> Tuple[int, str, str]:
        """
        Execute a command on the target host.

        Args:
            args: Argument vector (already split).
            check_rc: If True, non-zero return codes should be treated as errors.

        Returns:
            Tuple ``(rc, stdout, stderr)``.
        """

    def log(self, msg: str = "", **kwargs: Any) -> None:
        """
        Write a log/debug message via the Ansible module.

        Args:
            msg: Message text.
            **kwargs: Additional structured log fields (module dependent).
        """


_PACMAN_Q_RE = re.compile(r"^(?P<name>\S+)\s+(?P<ver>\S+)\s*$", re.MULTILINE)
# "pkgver() {" marks a VCS package whose version is computed at build time.
_PKGBUILD_PKGVER_FUNC_RE = re.compile(r"^\s*pkgver\s*\(\s*\)", re.MULTILINE)
_PKGBUILD_PKGVER_RE = re.compile(r"^pkgver=(?P<version>.*)\s*$", re.MULTILINE)
_PKGBUILD_EPOCH_RE = re.compile(r"^epoch=(?P<epoch>.*)\s*$", re.MULTILINE)
_SRCINFO_PKGVER_RE = re.compile(r"^\s*pkgver\s*=\s*(?P<version>.*)\s*$", re.MULTILINE)
_SRCINFO_EPOCH_RE = re.compile(r"^\s*epoch\s*=\s*(?P<epoch>.*)\s*$", re.MULTILINE)
_PKGBUILD_PKGREL_RE = re.compile(r"^pkgrel=(?P<pkgrel>.*)\s*$", re.MULTILINE)
_SRCINFO_PKGREL_RE = re.compile(r"^\s*pkgrel\s*=\s*(?P<pkgrel>.*)\s*$", re.MULTILINE)


class Aur:
    """
    Implements AUR package installation/removal.

    Notes:
      - The module is expected to run as a non-root user that is allowed to build packages
        via makepkg (e.g. a dedicated 'aur_builder' user).
      - Repository-based installation is recommended. The tarball-based installation path
        exists as a fallback when no repository URL is provided.
    """

    def __init__(self, module: AnsibleModuleLike):
        """
        Initialize helper state from Ansible module parameters.
        """
        self.module: AnsibleModuleLike = module
        self.module.log("Aur::__init__()")

        self.state: str = module.params.get("state")
        self.name: str = module.params.get("name")
        self.repository: Optional[str] = module.params.get("repository")
        self.extra_args: Optional[List[str]] = module.params.get("extra_args")

        # Cached state for idempotency decisions during this module run.
        self._installed_version: Optional[str] = None
        self._installed_version_full: Optional[str] = None

        self.pacman_binary: Optional[str] = self.module.get_bin_path("pacman", True)
        self.git_binary: Optional[str] = self.module.get_bin_path("git", True)

    def run(self) -> Dict[str, Any]:
        """
        Execute the requested state transition.

        Returns:
          A result dictionary consumable by Ansible's exit_json().
        """
        self.module.log("Aur::run()")

        installed, installed_version, installed_version_full = self.package_installed(
            self.name
        )

        # Store installed version for use by other code paths (e.g. AUR tarball installs).
        self._installed_version = installed_version
        self._installed_version_full = installed_version_full

        if self._installed_version_full:
            self.module.log(
                msg=f"  {self.name} full version: {self._installed_version_full}"
            )

        self.module.log(
            msg=f"  {self.name} is installed: {installed} / version: {installed_version}"
        )

        if installed and self.state == "absent":
            sudo_binary = self.module.get_bin_path("sudo", True)

            args: List[str] = [
                sudo_binary,
                self.pacman_binary or "pacman",
                "--remove",
                # no --cascade: packages depending on this one are not removed silently;
                # pacman fails instead and names them.
                "--recursive",
                "--noconfirm",
                self.name,
            ]

            rc, _out, err = self._exec(args)

            if rc == 0:
                return dict(
                    changed=True, msg=f"Package {self.name} successfully removed."
                )
            return dict(
                failed=True,
                changed=False,
                msg=f"An error occurred while removing the package {self.name}: {err}",
            )

        if self.state == "present":
            if self.repository:
                rc, out, err, changed = self.install_from_repository(installed_version)
                # An unchanged result carries the idempotency message in ``out``.
                msg = (
                    out
                    if rc == 0 and not changed and out
                    else f"Package {self.name} successfully installed."
                )
            else:
                rc, out, err, changed = self.install_from_aur()
                msg = (
                    out
                    if rc == 0 and out
                    else f"Package {self.name} successfully installed."
                )

            if rc == 0:
                return dict(failed=False, changed=changed, msg=msg)
            return dict(failed=True, msg=err)

        return dict(
            failed=False,
            changed=False,
            msg="It's all right. Keep moving! There is nothing to see!",
        )

    def package_installed(
        self, package: str
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        Query pacman once and return the installation state and version strings.

        A single "pacman --query" call yields both the comparable version key
        (epoch+pkgver, without pkgrel) and the full version string. The full string
        matches pacman's "<epoch>:<pkgver>-<pkgrel>" format (epoch optional).

        Args:
          package: Pacman package name to check.

        Returns:
          Tuple (installed, version_key, full_version)
            - installed: True if pacman reports the package is installed.
            - version_key: '<epoch>:<pkgver>' without pkgrel (epoch optional) or None.
            - full_version: '<epoch>:<pkgver>-<pkgrel>' (epoch optional) or None.
        """
        self.module.log(f"Aur::package_installed(package: {package})")

        args: List[str] = [
            self.pacman_binary or "pacman",
            "--query",
            package,
        ]

        rc, out, _err = self._exec(args, check=False)

        version_key: Optional[str] = None
        full_version: Optional[str] = None
        if out:
            m = _PACMAN_Q_RE.search(out)
            if m and m.group("name") == package:
                full_version = m.group("ver")
                # pacman prints "<epoch>:<pkgver>-<pkgrel>" (epoch optional).
                version_key = (
                    full_version.rsplit("-", 1)[0]
                    if "-" in full_version
                    else full_version
                )

        return (rc == 0, version_key, full_version)

    def run_makepkg(self, directory: str) -> Tuple[int, str, str]:
        """
        Run makepkg to build and install a package.

        Args:
          directory: Directory containing the PKGBUILD.

        Returns:
          Tuple (rc, out, err) from the makepkg execution.
        """
        self.module.log(f"Aur::run_makepkg(directory: {directory})")
        self.module.log(f"  current dir : {os.getcwd()}")

        if not os.path.exists(directory):
            return (1, "", f"Directory '{directory}' does not exist.")

        makepkg_binary = self.module.get_bin_path("makepkg", required=True) or "makepkg"

        args: List[str] = [
            makepkg_binary,
            "--syncdeps",
            "--install",
            "--noconfirm",
            "--needed",
            "--clean",
        ]

        if self.extra_args:
            args += self.extra_args

        with self._pushd(directory):
            rc, out, err = self._exec(args, check=False)

        return (rc, out, err)

    def install_from_aur(self) -> Tuple[int, str, str, bool]:
        """
        Install a package by downloading its source tarball from AUR.

        Returns:
          Tuple (rc, out, err, changed)
        """
        self.module.log("Aur::install_from_aur()")

        try:
            rpc = self._aur_rpc_info(self.name)
        except Exception as exc:
            return (1, "", f"Failed to query AUR RPC API: {exc}", False)

        if rpc.get("resultcount") != 1:
            return (1, "", f"Package '{self.name}' not found on AUR.", False)

        result = rpc["results"][0]
        url_path = result.get("URLPath")
        if not url_path:
            return (1, "", f"AUR did not return a source URL for '{self.name}'.", False)

        tar_url = f"https://aur.archlinux.org/{url_path}"
        self.module.log(f"  tarball url {tar_url}")

        try:
            f = open_url(tar_url)
        except Exception as exc:
            return (1, "", f"Failed to download AUR tarball: {exc}", False)

        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                with tarfile.open(mode="r|*", fileobj=f) as tar:
                    self._safe_extract_stream(tar, tmpdir)

                build_dir = self._find_pkgbuild_dir(tmpdir)
                if not build_dir:
                    return (
                        1,
                        "",
                        "Unable to locate PKGBUILD in extracted source tree.",
                        False,
                    )

                up_to_date = self._vcs_installed(build_dir) or self._already_installed(
                    *self._read_upstream_metadata(build_dir)
                )
                if up_to_date:
                    return (0, up_to_date, "", False)

                rc, out, err = self.run_makepkg(build_dir)
        except Exception as exc:
            return (1, "", f"Failed to extract/build AUR source: {exc}", False)

        return (rc, out, err, rc == 0)

    def install_from_repository(
        self, installed_version: Optional[str]
    ) -> Tuple[int, str, str, bool]:
        """
        Install a package from a Git repository (recommended).

        Args:
          installed_version: Currently installed version key '<epoch>:<pkgver>' without pkgrel (epoch optional) or None.

        Returns:
          Tuple (rc, out, err, changed)

        When the requested version is already installed, the function returns rc=0
        with changed=False and an idempotency message in ``out``.
        """
        self.module.log(
            f"Aur::install_from_repository(installed_version: {installed_version})"
        )

        base_dir = str(Path.home())
        repo_dir = os.path.join(base_dir, self.name)

        with self._pushd(base_dir):
            if not os.path.exists(repo_dir):
                rc, out, err = self.git_clone(repository=self.repository or "")
                if rc != 0:
                    return (rc, out, f"Unable to run 'git clone': {(err or out).strip()}", False)

        with self._pushd(repo_dir):
            if os.path.exists(".git"):
                rc, out, err = self.git_pull()
                if rc != 0:
                    return (rc, out, f"Unable to run 'git pull': {(err or out).strip()}", False)

        with self._pushd(repo_dir):
            pkgbuild_file = "PKGBUILD"
            if not os.path.exists(pkgbuild_file):
                return (1, "", "Unable to find PKGBUILD.", False)

            up_to_date = self._vcs_installed(os.getcwd()) or self._already_installed(
                *self._read_upstream_metadata(os.getcwd()),
                installed_version=installed_version,
            )
            if up_to_date:
                return (0, up_to_date, "", False)

            rc, out, err = self.run_makepkg(repo_dir)

        return (rc, out, err, rc == 0)

    def git_clone(self, repository: str) -> Tuple[int, str, str]:
        """
        Clone the repository into a local directory named after the package.

        Returns:
          Tuple (rc, out, err)
        """
        self.module.log(f"Aur::git_clone(repository: {repository})")

        if not self.git_binary:
            return (1, "", "git not found")

        args: List[str] = [
            self.git_binary,
            "clone",
            repository,
            self.name,
        ]

        rc, out, err = self._exec(args)
        return (rc, out, err)

    def git_pull(self) -> Tuple[int, str, str]:
        """
        Update an existing Git repository.

        Returns:
          Tuple (rc, out, err)
        """
        self.module.log("Aur::git_pull()")

        if not self.git_binary:
            return (1, "", "git not found")

        args: List[str] = [
            self.git_binary,
            "pull",
        ]

        rc, out, err = self._exec(args)
        return (rc, out, err)

    def _exec(self, cmd: Sequence[str], check: bool = False) -> Tuple[int, str, str]:
        """
        Execute a command via Ansible's run_command().

        Args:
          cmd: Argument vector (already split).
          check: If True, fail the module on non-zero return code.

        Returns:
          Tuple (rc, out, err)
        """
        self.module.log(f"Aur::_exec(cmd: {cmd}, check: {check})")

        rc, out, err = self.module.run_command(list(cmd), check_rc=check)

        if rc != 0:
            self.module.log(f"  rc : '{rc}'")
            self.module.log(f"  out: '{out}'")
            self.module.log(f"  err: '{err}'")

        return (rc, out, err)

    # -------------------------------------------------------------------------
    # Internal helpers
    # -------------------------------------------------------------------------

    @contextmanager
    def _pushd(self, directory: str) -> Iterator[None]:
        """
        Temporarily change the current working directory.

        This avoids leaking state across module runs and improves correctness of
        commands like makepkg, git clone, and git pull.
        """
        self.module.log(f"Aur::_pushd(directory: {directory})")

        prev = os.getcwd()
        os.chdir(directory)
        try:
            yield
        finally:
            os.chdir(prev)

    def _aur_rpc_info(self, package: str) -> Dict[str, Any]:
        """
        Query the AUR RPC API for a package.

        Returns:
          Parsed JSON dictionary.
        """
        self.module.log(f"Aur::_aur_rpc_info(package: {package})")

        url = "https://aur.archlinux.org/rpc/?v=5&type=info&arg=" + urllib.parse.quote(
            package
        )
        self.module.log(f"  rpc url {url}")

        resp = open_url(url)
        return json.loads(resp.read().decode("utf-8"))

    def _safe_extract_stream(self, tar: tarfile.TarFile, target_dir: str) -> None:
        """
        Safely extract a tar stream into target_dir.

        This prevents path traversal attacks by validating each member's target path
        before extraction.
        """
        self.module.log(
            f"Aur::_safe_extract_stream(tar: {tar}, target_dir: {target_dir})"
        )

        target_real = os.path.realpath(target_dir)
        for member in tar:
            member_path = os.path.realpath(os.path.join(target_dir, member.name))
            if (
                not member_path.startswith(target_real + os.sep)
                and member_path != target_real
            ):
                raise ValueError(f"Blocked tar path traversal attempt: {member.name}")
            tar.extract(member, target_dir)

    def _find_pkgbuild_dir(self, root_dir: str) -> Optional[str]:
        """
        Locate the directory that contains the PKGBUILD file inside root_dir.
        """
        self.module.log(f"Aur::_find_pkgbuild_dir(root_dir: {root_dir})")

        for dirpath, _dirnames, filenames in os.walk(root_dir):
            if "PKGBUILD" in filenames:
                return dirpath
        return None

    def _read_pkgbuild_fields(
        self, pkgbuild_path: str
    ) -> Tuple[str, str, Optional[str]]:
        """
        Read pkgver, pkgrel and epoch from a PKGBUILD file in a single pass.

        Note:
          This is a best-effort parse. It does not execute PKGBUILD code, so values
          relying on shell expansion or a pkgver() function are not resolved.

        Returns:
          Tuple (pkgver, pkgrel, epoch); missing fields are "" / None.
        """
        self.module.log(f"Aur::_read_pkgbuild_fields(pkgbuild_path: {pkgbuild_path})")

        try:
            with open(pkgbuild_path, "r", encoding="utf-8") as f:
                data = f.read()
        except OSError as exc:
            self.module.log(msg=f"Unable to read PKGBUILD: {exc}")
            return ("", "", None)

        pkgver_m = _PKGBUILD_PKGVER_RE.search(data)
        pkgrel_m = _PKGBUILD_PKGREL_RE.search(data)
        epoch_m = _PKGBUILD_EPOCH_RE.search(data)

        pkgver = self._sanitize_scalar(pkgver_m.group("version")) if pkgver_m else ""
        pkgrel = self._sanitize_scalar(pkgrel_m.group("pkgrel")) if pkgrel_m else ""
        epoch = self._sanitize_scalar(epoch_m.group("epoch")) if epoch_m else None

        return (pkgver, pkgrel, epoch)

    def _read_srcinfo_fields(
        self, srcinfo_path: str
    ) -> Tuple[str, str, Optional[str]]:
        """
        Read pkgver, pkgrel and epoch from a .SRCINFO file in a single pass.

        Returns:
          Tuple (pkgver, pkgrel, epoch); missing fields are "" / None.
        """
        self.module.log(f"Aur::_read_srcinfo_fields(srcinfo_path: {srcinfo_path})")

        try:
            with open(srcinfo_path, "r", encoding="utf-8") as f:
                data = f.read()
        except OSError:
            return ("", "", None)

        pkgver_m = _SRCINFO_PKGVER_RE.search(data)
        pkgrel_m = _SRCINFO_PKGREL_RE.search(data)
        epoch_m = _SRCINFO_EPOCH_RE.search(data)

        pkgver = self._sanitize_scalar(pkgver_m.group("version")) if pkgver_m else ""
        pkgrel = self._sanitize_scalar(pkgrel_m.group("pkgrel")) if pkgrel_m else ""
        epoch = self._sanitize_scalar(epoch_m.group("epoch")) if epoch_m else None

        return (pkgver, pkgrel, epoch)

    def _read_upstream_metadata(self, directory: str) -> Tuple[str, str, Optional[str]]:
        """
        Read the upstream (pkgver, pkgrel, epoch) used for idempotency decisions.

        Static metadata in .SRCINFO is preferred; the function falls back to parsing
        PKGBUILD when .SRCINFO is missing or yields no usable fields. Each source file
        is read at most once. Callers derive the version key and the full version from
        the returned fields via _make_version_key() / _make_full_version().

        Returns:
          Tuple (pkgver, pkgrel, epoch); missing fields are "" / None.
        """
        self.module.log(f"Aur::_read_upstream_metadata(directory: {directory})")

        srcinfo_path = os.path.join(directory, ".SRCINFO")
        if os.path.exists(srcinfo_path):
            pkgver, pkgrel, epoch = self._read_srcinfo_fields(srcinfo_path)
            if pkgver or pkgrel or epoch:
                return (pkgver, pkgrel, epoch)

        pkgbuild_path = os.path.join(directory, "PKGBUILD")
        if os.path.exists(pkgbuild_path):
            return self._read_pkgbuild_fields(pkgbuild_path)

        return ("", "", None)

    def _sanitize_scalar(self, value: str) -> str:
        """
        Sanitize a scalar value extracted from PKGBUILD/.SRCINFO.

        This removes surrounding quotes and trims whitespace. It is intentionally conservative
        and does not attempt to evaluate shell expansions or PKGBUILD functions.
        """
        self.module.log(f"Aur::_sanitize_scalar(value: {value})")

        v = value.strip()
        if (v.startswith('"') and v.endswith('"')) or (
            v.startswith("'") and v.endswith("'")
        ):
            v = v[1:-1].strip()

        return v

    def _vcs_installed(self, build_dir: str) -> Optional[str]:
        """
        Treat an installed VCS package (PKGBUILD with a pkgver() function) as up to date.

        pkgver() computes the real version at build time (e.g. from git describe); the
        static pkgver in PKGBUILD/.SRCINFO is older and would never match the installed
        version, so the package would be rebuilt on every run.

        Returns:
          The idempotency message if such a package is installed, otherwise None.
        """
        if not self._installed_version_full:
            return None
        try:
            with open(os.path.join(build_dir, "PKGBUILD"), "r", encoding="utf-8") as fh:
                pkgbuild = fh.read()
        except OSError:
            return None
        if not _PKGBUILD_PKGVER_FUNC_RE.search(pkgbuild):
            return None
        return (
            f"Version {self._installed_version_full} is installed "
            "(VCS package with pkgver(): not rebuilt automatically)."
        )

    def _already_installed(
        self,
        pkgver: str,
        pkgrel: str,
        epoch: Optional[str],
        installed_version: Optional[str] = None,
    ) -> Optional[str]:
        """
        Compare the installed version with the upstream metadata.

        Full versions (epoch:pkgver-pkgrel) are compared when upstream provides a pkgrel, so
        pkgrel-only bumps trigger a rebuild. Without a parsable pkgrel only epoch:pkgver is
        compared; the installed full version always carries a pkgrel and would never match.

        Args:
          pkgver, pkgrel, epoch: Upstream fields as returned by _read_upstream_metadata().
          installed_version: Installed version key; defaults to the one read in run().

        Returns:
          The idempotency message if the upstream version is installed, otherwise None.
        """
        installed_key = installed_version or self._installed_version
        upstream_key = self._make_version_key(pkgver=pkgver, epoch=epoch)
        upstream_full = self._make_full_version(pkgver=pkgver, pkgrel=pkgrel, epoch=epoch)

        self.module.log(msg=f"upstream version: {upstream_full or upstream_key}")

        if self._installed_version_full and pkgrel.strip() and upstream_full:
            if self._installed_version_full == upstream_full:
                return f"Version {self._installed_version_full} is already installed."
        elif installed_key and upstream_key and installed_key == upstream_key:
            return f"Version {installed_key} is already installed."
        return None

    def _make_version_key(self, pkgver: str, epoch: Optional[str]) -> str:
        """
        Build a comparable version key.

        Pacman formats versions as: '<epoch>:<pkgver>-<pkgrel>' (epoch optional).
        This module compares '<epoch>:<pkgver>' (without pkgrel).
        """
        self.module.log(f"Aur::_make_version_key(pkgver: {pkgver}, epoch: {epoch})")

        pv = pkgver.strip()
        ep = self._sanitize_scalar(epoch) if epoch is not None else ""
        if ep and ep != "0":
            return f"{ep}:{pv}" if pv else f"{ep}:"

        return pv

    def _make_full_version(self, pkgver: str, pkgrel: str, epoch: Optional[str]) -> str:
        """
        Build a comparable full version string.

        The returned format matches pacman's version string:
          - "<epoch>:<pkgver>-<pkgrel>" (epoch optional)

        If pkgrel is empty, the function falls back to an epoch/pkgver-only key.
        """
        self.module.log(
            f"Aur::_make_full_version(pkgver: {pkgver}, pkgrel: {pkgrel}, epoch: {epoch})"
        )

        pv = pkgver.strip()
        pr = pkgrel.strip()
        ep = self._sanitize_scalar(epoch) if epoch is not None else ""

        base = f"{ep}:{pv}" if ep and ep != "0" else pv
        if not pr:
            return base

        return f"{base}-{pr}" if base else ""


# ===========================================
# Module execution.
# ===========================================


def main() -> None:
    """
    Entrypoint for the Ansible module.
    """
    args = dict(
        state=dict(default="present", choices=["present", "absent"]),
        repository=dict(type="str", required=False),
        name=dict(type="str", required=True),
        extra_args=dict(type="list", elements="str", required=False),
    )
    module = AnsibleModule(
        argument_spec=args,
        supports_check_mode=False,
    )

    aur = Aur(module)
    result = aur.run()

    module.log(msg=f"= result: {result}")

    finish(module, result)


# import module snippets
if __name__ == "__main__":
    main()
