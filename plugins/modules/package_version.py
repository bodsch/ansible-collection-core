#!/usr/bin/python
# -*- coding: utf-8 -*-

# (c) 2024-2026, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

from __future__ import print_function

import re

from ansible.module_utils import distro
from ansible.module_utils.basic import AnsibleModule, missing_required_lib
from ansible_collections.bodsch.core.plugins.module_utils.module_results import finish

__metaclass__ = type

# ---------------------------------------------------------------------------------------

DOCUMENTATION = r"""
---
module: package_version
version_added: 0.9.0
author: "Bodo Schulz (@bodsch) <me+ansible@bodsch.me>"

short_description: Attempts to determine the version of a package to be installed or already installed.

description:
    - Attempts to determine the version of a package to be installed or already installed.
    - Supports apt, pacman, dnf (or yum) as package manager.
    - Derivatives are recognised by C(ID_LIKE) in C(/etc/os-release) (for example Linux Mint, Raspbian, Manjaro).
    - With apt, C(state=available) refreshes the package lists first (C(apt-get update)); if that
      fails (no root, no network), the existing lists are used and a warning is shown.
      C(state=installed) and check mode do not refresh them.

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
    platforms: debian, archlinux, redhat

options:
  state:
    description:
      - The status of a package.
      - Defines whether the version of an already installed (C(installed)) package or the
        version of a package available for installation (C(available)) is output.
    type: str
    default: available
    choices:
      - installed
      - available
  package_version:
    description:
      - Has no effect and will be removed in version 3.0.0 of bodsch.core.
      - Passing it causes a deprecation warning.
    type: str
    default: ""
    required: false
  repository:
    description:
      - Name of the repository in which the search is being conducted.
      - This is only necessary for RedHat-based distributions.
    type: str
    default: ""
    required: false
  package_name:
    description:
      - Package name which is searched for in the system or via the package management.
    type: str
    required: true
"""

EXAMPLES = r"""
- name: get version of available package
  bodsch.core.package_version:
    package_name: nano
  register: package_version

- name: get version of available mariadb-server
  bodsch.core.package_version:
    state: available
    package_name: mariadb-server
  register: package_version

- name: get version of installed php-fpm
  bodsch.core.package_version:
    package_name: php-fpm
    state: installed
  register: package_version

- name: detect available mariadb version for RedHat based
  bodsch.core.package_version:
    state: available
    package_name: mariadb-server
    repository: MariaDB
  register: package_version
  when:
    - ansible_facts.os_family | lower == 'redhat'
    - mariadb_use_external_repo
"""

RETURN = r"""
available:
    description:
        - Version of the package, installed or available depending on O(state).
        - The key is called C(available) for both states.
    type: dict
    returned: success
    contains:
        full_version:
            description:
                - Version String
            type: str
            sample: "8.2.7"
        platform_version:
            description:
                - Version String with major and minor Part (e.g. 8.1)
            type: str
            sample: "8.2"
        major_version:
            description:
                - major Version (e.g. 8)
            type: str
            sample: "8"
        version_string_compressed:
            description:
                - Compressed variant of (C(full_version)) (e.g. 827).
                - Only needed for RedHat-based distributions.
            type: str
            sample: "827"
available_versions:
    description:
        - Partial search result when no version could be determined.
    type: str
    returned: failure
msg:
    description:
        - Status or error message.
    type: str
    returned: always
"""

# ---------------------------------------------------------------------------------------


class PackageVersion(object):
    """Look up the available version of a package with the distribution's package manager."""

    def __init__(self, module):

        self.module = module

        self.state = module.params.get("state")
        self.package_name = module.params.get("package_name")
        self.package_version = module.params.get("package_version")
        self.repository = module.params.get("repository")

        self.distribution = distro.id()
        self.version = distro.version()
        self.codename = distro.codename()

        self.module.log(
            msg=f"  - pkg       : {self.distribution} - {self.version} - {self.codename}"
        )

    def run(self):
        """
        Return the module result: C(available) holds full, platform, major and compressed
        version; failed=True for an unsupported distribution or an unknown package.
        """
        version = ""
        error = True
        msg = f"unknown or unsupported distribution: '{self.distribution}'"

        # The distribution and the ones it is based on (ID_LIKE), e.g. linuxmint -> ubuntu debian.
        family = {self.distribution.lower()} | set(distro.like().lower().split())

        if family & {"debian", "ubuntu"}:
            error, version, msg = self._search_apt()

        elif family & {"arch", "artix"}:
            error, version, msg = self._search_pacman()

        elif family & {
            "centos",
            "oracle",
            "redhat",
            "fedora",
            "rocky",
            "almalinux",
            "rhel",
        }:
            error, version, msg = self._search_yum()

        if error:
            return dict(failed=True, available_versions=version, msg=msg)

        if version is not None:
            major_version = None
            minor_version = None
            platform_version = None

            version_splitted = version.split(".")

            # self.module.log(msg=f"  - version_splitted  : {version_splitted}")
            major_version = version_splitted[0]

            if len(version_splitted) > 1:
                minor_version = version_splitted[1]

            if minor_version:
                platform_version = ".".join([major_version, minor_version])
            else:
                platform_version = major_version

            version = dict(
                full_version=version,
                platform_version=platform_version,
                major_version=major_version,
                version_string_compressed=version.replace(".", ""),
            )

        result = dict(failed=error, available=version, msg=msg)

        return result

    def _search_apt(self):
        """
        Look up the version with python3-apt.

        C(state=installed) reads the installed version, C(available) the newest candidate.
        Epoch (C(2:)) and Debian revision (C(-1), C(+93), C(~bpo)) are stripped.

        Returns:
            Tuple (error, version or None, message).
        """
        try:
            import apt
        except ImportError:
            self.module.fail_json(msg=missing_required_lib("python3-apt"))

        cache = apt.cache.Cache()

        # The installed version needs no package lists; only C(available) refreshes them.
        if self.state == "available" and not self.module.check_mode:
            try:
                cache.update()
            except Exception as error:
                # No root, no network or a locked list directory: use the existing lists.
                self.module.warn(f"apt-get update failed, using the existing package lists: {error}")

        try:
            cache.open()
        except Exception as error:
            self.module.fail_json(msg=f"could not open the apt cache: {error}")

        try:
            pkg = cache[self.package_name]
        except KeyError as error:
            self.module.log(msg=f"error         : {error}")
            return False, None, f"package {self.package_name} is not installed"

        if self.state == "installed":
            if not pkg.installed:
                return False, None, f"package {self.package_name} is not installed"
            raw_version = pkg.installed.version
        else:
            if not pkg.versions:
                return False, None, f"package {self.package_name} has no installable version"
            raw_version = pkg.versions[0].version

        # [epoch:]upstream_version[-debian_revision], e.g. 2:8.2+93, 1:10.11.6-0+deb12u1, 2.7.10
        match = re.match(r"^(?:\d+:)?(?P<version>.+?)(?=[-+~]|$)", raw_version)
        return False, match.group("version"), ""

    def _search_yum(self):
        """
        support dnf and - as fallback - yum
        """
        package_mgr = self.module.get_bin_path("dnf", False)

        if not package_mgr:
            package_mgr = self.module.get_bin_path("yum", True)

        if not package_mgr:
            return True, "", "no valid package manager (yum or dnf) found"

        package_version = self.package_version

        if package_version:
            package_version = package_version.replace(".", "")

        args = []
        args.append(package_mgr)

        args.append("info")
        args.append(self.package_name)

        if self.repository:
            args.append("--disablerepo")
            args.append("*")
            args.append("--enablerepo")
            args.append(self.repository)

        rc, out, err = self.module.run_command(args, check_rc=False)

        version = ""

        if rc == 0:
            versions = []

            pattern = re.compile(r".*Version.*: (?P<version>.*)", re.MULTILINE)
            # pattern = re.compile(
            #     r"^{0}[0-9+].*\.x86_64.*(?P<version>[0-9]+\.[0-9]+)\..*@(?P<repo>.*)".format(self.package_name),
            #     re.MULTILINE
            # )

            for line in out.splitlines():
                self.module.log(msg=f"  line     : {line}")
                for match in re.finditer(pattern, line):
                    result = re.search(pattern, line)
                    versions.append(result.group("version"))

            self.module.log(msg=f"versions      : '{versions}'")

            if len(versions) == 0:
                msg = "nothing found"
                error = True

            if len(versions) == 1:
                msg = ""
                error = False
                version = versions[0]

            if len(versions) > 1:
                msg = "more then one result found! choose one of them!"
                error = True
                version = ", ".join(versions)
        else:
            msg = f"package {self.package_name} not found"
            error = False
            version = None

        return error, version, msg

    def _search_pacman(self):
        """
        Look up the version with pacman (C(--query --search) or C(--sync --search)).

        Only the package with exactly this name counts; the epoch (C(1:)) and the pkgrel
        are stripped.

        Returns:
            Tuple (error, version or None, message).
        """
        pacman_bin = self.module.get_bin_path("pacman", True)

        args = [pacman_bin]
        if self.state == "installed":
            args.append("--query")
        else:
            args.append("--noconfirm")
            args.append("--sync")
        args.append("--search")
        args.append(self.package_name)

        rc, out, err = self._pacman(args)

        if rc != 0:
            return False, None, f"package {self.package_name} not found"

        # e.g. "extra/gtk3 1:3.24.52-2 [installed]"
        pattern = re.compile(
            r"^(?P<repository>\S+)/{} (?:\d+:)?(?P<version>\d+(\.\d+){{0,2}}(\.\*)?)-".format(
                re.escape(self.package_name)
            ),
            re.MULTILINE,
        )
        result = re.search(pattern, out)
        if not result:
            return False, None, f"package {self.package_name} not found (only similar names)"

        return False, result.group("version"), ""

    def _pacman(self, cmd):
        """
        support pacman
        """
        rc, out, err = self.module.run_command(cmd, check_rc=False)

        if rc != 0:
            self.module.log(msg=f"  rc : '{rc}'")
            self.module.log(msg=f"  out: '{out}'")
            self.module.log(msg=f"  err: '{err}'")

        return rc, out, err


def main():

    args = dict(
        state=dict(
            choices=[
                "installed",
                "available",
            ],
            default="available",
        ),
        package_name=dict(required=True, type="str"),
        package_version=dict(
            required=False,
            default="",
            removed_in_version="3.0.0",
            removed_from_collection="bodsch.core",
        ),
        repository=dict(required=False, default=""),
    )

    module = AnsibleModule(
        argument_spec=args,
        supports_check_mode=True,
    )

    result = PackageVersion(module).run()

    module.log(msg=f"= result : '{result}'")

    finish(module, result)


# import module snippets
if __name__ == "__main__":
    main()
