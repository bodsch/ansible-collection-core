#!/usr/bin/python
# -*- coding: utf-8 -*-

# (c) 2026, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

from __future__ import absolute_import, division, print_function

import os
from typing import Any, Dict, List, Mapping, Optional, Protocol, Sequence, Tuple

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.bodsch.core.plugins.module_utils.deb822_repo import (
    Deb822RepoManager,
    Deb822RepoSpec,
)

# ---------------------------------------------------------------------------------------

DOCUMENTATION = r"""
module: apt_sources
version_added: '2.9.0'
author: "Bodo Schulz (@bodsch) <me+ansible@bodsch.me>"

short_description: "Manage APT deb822 (.sources) repositories with repo-specific keyrings."
description:
  - "Creates/removes deb822 formatted APT repository files in /etc/apt/sources.list.d."
  - "Supports importing repo-specific signing keys either via downloading a key file (with optional
    dearmor/validation) or by installing a keyring .deb package (e.g. Sury keyring)."
  - "Optionally runs apt-get update when changes occur."

options:
  name:
    description: "Logical name of the repository (used for defaults like filename)."
    type: str
    required: true
  state:
    description: "Whether the repository should be present or absent."
    type: str
    choices: [present, absent]
    default: present
  dest:
    description: "Full path of the .sources file. If omitted, computed from filename/name."
    type: path
  filename:
    description: "Filename under /etc/apt/sources.list.d/ (must end with .sources)."
    type: str
  types:
    description: "Repository types (deb, deb-src)."
    type: list
    elements: str
    default: ["deb"]
  uris:
    description: "Base URIs of the repository."
    type: list
    elements: str
    required: true
  suites:
    description: "Suites / distributions (e.g. bookworm). If suite ends with '/', Components must be omitted."
    type: list
    elements: str
    required: true
  components:
    description: "Components (e.g. main, contrib). Required unless suite is a path ending in '/'."
    type: list
    elements: str
    default: []
  architectures:
    description: "Restrict repository to architectures (e.g. amd64)."
    type: list
    elements: str
    default: []
  enabled:
    description: "Whether the source is enabled (Enabled: yes/no)."
    type: bool
    default: true
  signed_by:
    description: "Absolute path to a keyring file used as Signed-By. If omitted and key.method is download/deb, derived from key config."
    type: path
  key:
    description: "Key import configuration."
    type: dict
    suboptions:
      method:
        description: "How to manage keys."
        type: str
        choices: [none, download, deb]
        default: none
      url:
        description: "URL to download the key (download) or keyring .deb (deb)."
        type: str
      dest:
        description: "Destination keyring path for method=download."
        type: str
      checksum:
        description: "Optional SHA256 checksum of downloaded content (raw download). Enables strict idempotence and integrity checks."
        type: str
      dearmor:
        description: "If true and downloaded key is ASCII armored, dearmor via gpg to a binary keyring."
        type: bool
        default: true
      validate:
        description: "If true, validate the final key file via gpg --show-keys."
        type: bool
        default: true
      mode:
        description: "File mode for key files / deb cache files."
        type: str
        default: "0644"
      deb_cache_path:
        description: "Destination path for downloaded .deb when method=deb."
        type: str
      deb_keyring_path:
        description: "Explicit keyring path provided by that .deb (if auto-detection is not possible)."
        type: str
  update_cache:
    description:
      - Run C(apt-get update) if the repository file or the key changed (also for C(state=absent)).
      - If the update fails after a change of the repository file, the previous file is restored
        (a new file is removed) and the module fails, so the next run tries again.
    type: bool
    default: false

attributes:
  check_mode:
    description: Can run in check_mode and return changed status prediction without modifying target.
    support: full
    details:
      - Keys and keyring packages are downloaded to temporary files to predict changes; nothing is written,
        installed or updated.
  diff_mode:
    description: Will return details on what has changed (or possibly needs changing in check_mode), when in diff mode.
    support: none
  platform:
    description: Target OS/families that can be operated against.
    support: full
    platforms: debian
"""

EXAMPLES = r"""
- name: Add Sury repo via keyring deb package (Debian)
  bodsch.core.apt_sources:
    name: debsuryorg
    uris: ["https://packages.sury.org/php/"]
    suites: ["{{ ansible_facts.distribution_release }}"]
    components: ["main"]
    key:
      method: deb
      url: "https://packages.sury.org/debsuryorg-archive-keyring.deb"
      deb_cache_path: "/var/cache/apt/debsuryorg-archive-keyring.deb"
      # optional if auto-detect fails:
      # deb_keyring_path: "/usr/share/keyrings/debsuryorg-archive-keyring.gpg"
    update_cache: true
  become: true

- name: Add CZ.NIC repo via key download (bookworm)
  bodsch.core.apt_sources:
    name: cznic-labs-knot-resolver
    uris: ["https://pkg.labs.nic.cz/knot-resolver"]
    suites: ["bookworm"]
    components: ["main"]
    key:
      method: download
      url: "https://pkg.labs.nic.cz/gpg"
      dest: "/usr/share/keyrings/cznic-labs-pkg.gpg"
      dearmor: true
      validate: true
    update_cache: true
  become: true
"""

RETURN = r"""
repo_path:
  description: Path to the managed .sources file.
  returned: always
  type: str
key_path:
  description:
    - Path to the keyring file used as Signed-By (O(signed_by), or derived from O(key)).
    - C(null) if neither is set.
  returned: always
  type: str
changed:
  description: Whether any change was made.
  returned: always
  type: bool
messages:
  description: Informational messages about performed actions.
  returned: always
  type: list
  elements: str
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


class AptSources:
    """
    Manage APT deb822 (.sources) repositories with repo-specific keyrings.

    This class is the orchestration layer used by the module entrypoint. It delegates the
    actual file/key handling to :class:`Deb822RepoManager` and is responsible for:
      - computing the target .sources path
      - ensuring/removing repository key material (method=download or method=deb)
      - ensuring/removing the repository file
      - optionally running ``apt-get update`` when changes occur
    """

    module = None

    def __init__(self, module: AnsibleModuleLike):
        """
        Initialize the handler and snapshot module parameters.

        Args:
            module: An AnsibleModule-like object providing ``params``, logging and command execution.
        """
        self.module = module

        self.module.log("AptSources::__init__()")

        self.name = module.params.get("name")
        self.state = module.params.get("state")
        self.destination = module.params.get("dest")
        self.filename = module.params.get("filename")
        self.types = module.params.get("types")
        self.uris = module.params.get("uris")
        self.suites = module.params.get("suites")
        self.components = module.params.get("components")
        self.architectures = module.params.get("architectures")
        self.enabled = module.params.get("enabled")
        self.update_cache = module.params.get("update_cache")
        self.signed_by = module.params.get("signed_by")
        # `key` is optional: without it no key material is managed.
        self.keys: Dict[str, Any] = dict(module.params.get("key") or {"method": "none"})

    def run(self) -> Dict[str, Any]:
        """
        Apply the requested repository state.

        For ``state=present`` the method ensures the signing key (if configured) and then writes the
        deb822 repository file. For ``state=absent`` it removes the repository file and any managed
        key material.

        Invalid input (filename, suites/components combination) fails before anything is changed.

        Returns:
            A result dictionary intended for ``module.exit_json()``, containing:

            - ``changed``: Whether any managed resource changed.
            - ``repo_path``: Path to the managed ``.sources`` file.
            - ``key_path``: Path to the keyring file used for ``Signed-By`` (if any).
            - ``messages``: Informational messages describing performed actions.
        """
        self.module.log("AptSources::run()")

        mng = Deb822RepoManager(self.module)
        check_mode = bool(self.module.check_mode)

        try:
            repo_path = self._ensure_sources_path(
                mng, self.name, self.destination, self.filename
            )
            if self.state == "present":
                # validate before a key is downloaded or a package installed
                self._spec(signed_by=None).validate()
        except ValueError as exc:
            self.module.fail_json(msg=f"apt_sources: {exc}")

        if self.state == "absent":
            return self._absent(mng, repo_path, check_mode)
        return self._present(mng, repo_path, check_mode)

    def _spec(self, signed_by: Optional[str]) -> Deb822RepoSpec:
        """Build the repository spec from the module parameters."""
        return Deb822RepoSpec(
            types=self.types,
            uris=self.uris,
            suites=self.suites,
            components=self.components,
            architectures=self.architectures,
            enabled=self.enabled,
            signed_by=signed_by,
        )

    def _absent(
        self, mng: Deb822RepoManager, repo_path: str, check_mode: bool
    ) -> Dict[str, Any]:
        """Remove the repository file and the managed key material."""
        changed = False
        messages: List[str] = []

        if mng.remove_file(path=repo_path, check_mode=check_mode):
            changed = True
            messages.append(f"removed repo file: {repo_path}")

        key_res = mng.remove_key(
            key_cfg=self.keys, signed_by=self.signed_by, check_mode=check_mode
        )
        messages.extend(key_res.messages)
        changed = changed or key_res.changed

        if self.update_cache and changed:
            messages.append(self._update_cache(mng, check_mode))

        return dict(
            changed=changed,
            repo_path=repo_path,
            key_path=(self.signed_by or key_res.key_path),
            messages=messages,
        )

    def _present(
        self, mng: Deb822RepoManager, repo_path: str, check_mode: bool
    ) -> Dict[str, Any]:
        """Ensure the key material and the repository file; update the cache if asked."""
        messages: List[str] = []

        key_res = mng.ensure_key(key_cfg=self.keys, check_mode=check_mode)
        messages.extend(key_res.messages)

        signed_by: Optional[str] = self.signed_by or key_res.key_path

        # Kept to undo the change if apt-get update fails afterwards.
        previous: Optional[bytes] = None
        if os.path.isfile(repo_path):
            with open(repo_path, "rb") as fh:
                previous = fh.read()

        repo_res = mng.ensure_repo_file(
            repo_path=repo_path,
            spec=self._spec(signed_by),
            mode=0o644,
            check_mode=check_mode,
        )
        if repo_res.changed:
            messages.append(f"updated repo file: {repo_path}")

        changed = key_res.changed or repo_res.changed

        # Update the cache only if something changed
        if self.update_cache and changed:
            restore = (lambda: self._restore(repo_path, previous)) if repo_res.changed else None
            messages.append(self._update_cache(mng, check_mode, restore))

        return dict(
            changed=changed,
            repo_path=repo_path,
            key_path=signed_by,
            messages=messages,
        )

    def _update_cache(self, mng: Deb822RepoManager, check_mode: bool, restore=None) -> str:
        """
        Run apt-get update; on failure call ``restore`` and fail the module.

        Restoring the previous repository file keeps apt usable on the host and makes the
        next run detect the change again, so the update is retried.
        """
        if check_mode:
            return "check_mode: would run apt-get update"

        rc, out, err = mng.run_apt_update()
        if rc != 0:
            note = ""
            if restore is not None:
                restore()
                note = " The repository file was restored to its previous state."
            self.module.fail_json(msg=f"apt-get update failed (rc={rc}): {(err or out).strip()}{note}")

        return "apt-get update executed"

    @staticmethod
    def _restore(repo_path: str, previous: Optional[bytes]) -> None:
        """Put back the previous content of ``repo_path``, or remove a newly created file."""
        if previous is None:
            if os.path.exists(repo_path):
                os.remove(repo_path)
            return
        with open(repo_path, "wb") as fh:
            fh.write(previous)

    def _ensure_sources_path(
        self,
        manager: Deb822RepoManager,
        name: str,
        dest: Optional[str],
        filename: Optional[str],
    ) -> str:
        """
        Determine the destination path of the ``.sources`` file.

        If ``dest`` is provided it is returned unchanged. Otherwise a filename is derived from
        ``filename`` or ``name``, validated, and placed under ``/etc/apt/sources.list.d/``.

        Args:
            manager: Repo manager used for validation.
            name: Logical repository name.
            dest: Explicit destination path (optional).
            filename: Filename (optional, must end in ``.sources``).

        Returns:
            The absolute path of the repository file to manage.
        """

        if dest:
            return dest

        fn = filename or f"{name}.sources"
        # validate filename rules and suffix
        manager.validate_filename(fn)
        return f"/etc/apt/sources.list.d/{fn}"


def main() -> None:
    """
    Entrypoint for the Ansible module.

    Parses module arguments, executes the handler and returns the result via ``exit_json``.
    """
    args = dict(
        name=dict(type="str", required=True),
        state=dict(type="str", choices=["present", "absent"], default="present"),
        dest=dict(type="path", required=False),
        filename=dict(type="str", required=False),
        types=dict(type="list", elements="str", default=["deb"]),
        uris=dict(type="list", elements="str", required=True),
        suites=dict(type="list", elements="str", required=True),
        components=dict(type="list", elements="str", default=[]),
        architectures=dict(type="list", elements="str", default=[]),
        enabled=dict(type="bool", default=True),
        signed_by=dict(type="path", required=False),
        # public signing keys and keyring paths, not secrets
        key=dict(
            type="dict",
            required=False,
            no_log=False,
            options=dict(
                method=dict(
                    type="str", choices=["none", "download", "deb"], default="none"
                ),
                url=dict(type="str", required=False),
                dest=dict(type="str", required=False),
                checksum=dict(type="str", required=False),
                dearmor=dict(type="bool", default=True),
                validate=dict(type="bool", default=True),
                mode=dict(type="str", default="0644"),
                deb_cache_path=dict(type="str", required=False),
                deb_keyring_path=dict(type="str", required=False, no_log=False),
            ),
        ),
        update_cache=dict(type="bool", default=False),
    )
    module = AnsibleModule(
        argument_spec=args,
        supports_check_mode=True,
    )

    handler = AptSources(module)
    result = handler.run()

    module.log(msg=f"= result: {result}")

    module.exit_json(**result)


if __name__ == "__main__":
    main()
