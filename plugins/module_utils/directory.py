# -*- coding: utf-8 -*-

# (c) 2020-2023, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

import grp
import os
import pwd

from ansible_collections.bodsch.core.plugins.module_utils.lists import find_in_list


def _to_mode(mode):
    """
    Convert a mode given as octal string (``"0750"``, ``"750"``) or as int written
    with octal digits (``750``) into the number for os.chmod.

    Raises:
        ValueError: the value is no octal mode.
    """
    if isinstance(mode, bool):
        raise ValueError(f"invalid mode {mode!r}")
    return int(str(mode), base=8)


def _to_uid(owner):
    """uid for a user name or a numeric uid (int or string)."""
    try:
        return pwd.getpwnam(str(owner)).pw_uid
    except KeyError:
        return int(owner)


def _to_gid(group):
    """gid for a group name or a numeric gid (int or string)."""
    try:
        return grp.getgrnam(str(group)).gr_gid
    except KeyError:
        return int(group)


def create_directory(directory, owner=None, group=None, mode=None):
    """
    Create ``directory`` with its parents and set mode and ownership.

    Args:
        directory: path to create; an existing directory is fine.
        owner: user name or uid; None keeps the owner.
        group: group name or gid; None keeps the group.
        mode: octal mode as string (``"0750"``) or int (``750``); None keeps it.

    Returns:
        bool: True when the directory exists afterwards.
    """
    os.makedirs(directory, exist_ok=True)

    if mode is not None:
        os.chmod(directory, _to_mode(mode))

    if owner is not None or group is not None:
        uid = _to_uid(owner) if owner is not None else -1
        gid = _to_gid(group) if group is not None else -1
        os.chown(directory, uid, gid)

    return os.path.isdir(directory)


def create_directory_tree(directory_tree, current_state):
    """
    Create the ``source`` directories of a mount list and apply ``source_handling``.

    Args:
        directory_tree: list of dicts with ``source`` and an optional
            ``source_handling`` dict (``create``, ``owner``, ``group``, ``mode``).
            ``create: false`` skips creating the directory.
        current_state: list of ``{source: {"owner": uid, "group": gid}}`` dicts;
            when only owner or group is forced, the other one is taken from here
            (0 when unknown).
    """
    for entry in directory_tree:
        source = entry.get("source")
        source_handling = entry.get("source_handling", {})
        force_create = source_handling.get("create", None)
        force_owner = source_handling.get("owner", None)
        force_group = source_handling.get("group", None)
        force_mode = source_handling.get("mode", None)

        curr = find_in_list(current_state, source)

        current_owner = curr[source].get("owner")
        current_group = curr[source].get("group")

        if force_create is None or force_create:
            os.makedirs(source, exist_ok=True)

        if os.path.isdir(source) and force_mode is not None:
            os.chmod(source, _to_mode(force_mode))

        if (force_owner is not None or force_group is not None) and os.path.isdir(source):
            if force_owner is not None:
                uid = _to_uid(force_owner)
            elif current_owner is not None:
                uid = current_owner
            else:
                uid = 0

            if force_group is not None:
                gid = _to_gid(force_group)
            elif current_group is not None:
                gid = current_group
            else:
                gid = 0

            os.chown(source, int(uid), int(gid))


def permstr_to_octal(modestr, umask):
    """
    Convert a Unix permission string (rw-r--r--) into a mode (0644)
    """
    revstr = modestr[::-1]
    mode = 0
    for j in range(0, 3):
        for i in range(0, 3):
            if revstr[i + 3 * j] in ["r", "w", "x", "s", "t"]:
                mode += 2 ** (i + 3 * j)

    return mode & ~umask


def current_state(directory):
    """
    Return (uid, gid, mode) of ``directory``; mode as 4-digit octal string (``"0755"``).
    All three are None when the directory does not exist.
    """
    current_owner = None
    current_group = None
    current_mode = None

    if os.path.isdir(directory):
        _state = os.stat(directory)
        try:
            current_owner = pwd.getpwuid(_state.st_uid).pw_uid
        except KeyError:
            pass

        try:
            current_group = grp.getgrgid(_state.st_gid).gr_gid
        except KeyError:
            pass

        try:
            current_mode = oct(_state.st_mode)[-4:]
        except KeyError:
            pass

    return current_owner, current_group, current_mode


def fix_ownership(directory, force_owner=None, force_group=None, force_mode=None):
    """
    Set mode and ownership of an existing directory.

    Args:
        directory: the directory; nothing happens when it does not exist.
        force_owner: user name or uid; None keeps the owner.
        force_group: group name or gid; None keeps the group.
        force_mode: octal mode as string (``"0750"``) or int (``750``); None keeps it.

    Returns:
        tuple: (changed, error_msg). error_msg is None, or the reason why the mode
        was not applied (invalid mode); ownership is still applied in that case.
    """
    changed = False
    error_msg = None

    if not os.path.isdir(directory):
        return changed, error_msg

    current_owner, current_group, current_mode = current_state(directory)

    if force_mode is not None:
        try:
            mode = _to_mode(force_mode)
        except ValueError:
            error_msg = f"invalid mode '{force_mode}' for {directory}"
        else:
            if current_mode is None or int(current_mode, base=8) != mode:
                os.chmod(directory, mode)

    if force_owner is not None or force_group is not None:
        uid = _to_uid(force_owner) if force_owner is not None else -1
        gid = _to_gid(force_group) if force_group is not None else -1
        if (uid != -1 and uid != current_owner) or (gid != -1 and gid != current_group):
            os.chown(directory, uid, gid)

    if current_state(directory) != (current_owner, current_group, current_mode):
        changed = True

    return changed, error_msg
