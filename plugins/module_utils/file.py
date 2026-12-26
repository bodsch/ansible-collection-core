# -*- coding: utf-8 -*-

# (c) 2020-2023, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

import os


def create_link(source, destination, force=False):
    """
    Create the symlink O(destination) -> O(source).

    With O(force), an existing O(destination) (file or symlink, also a dangling one)
    is removed first; without it, an existing destination raises FileExistsError.
    """
    if force and os.path.lexists(destination):
        os.remove(destination)

    os.symlink(source, destination)


def remove_file(file_name):
    """Remove O(file_name) if it exists. Returns True if a file was removed."""
    if os.path.exists(file_name):
        os.remove(file_name)
        return True

    return False


def chmod(file_name, mode):
    """Set the octal string O(mode) on O(file_name) if the file exists and mode is not None."""
    if os.path.exists(file_name):
        if mode is not None:
            os.chmod(file_name, int(mode, base=8))
