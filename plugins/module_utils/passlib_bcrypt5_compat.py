# -*- coding: utf-8 -*-

# (c) 2026, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""
Compatibility helpers for using passlib 1.7.4 with bcrypt 5.x.

Background
----------
passlib 1.7.4 performs a bcrypt backend self-test (when the backend is loaded) that
uses a test secret longer than 72 bytes. bcrypt 5.x raises a ValueError for inputs
longer than 72 bytes instead of silently truncating, so passlib fails before user
code runs.

This module applies a targeted runtime patch: bcrypt.hashpw/checkpw truncate inputs
to 72 bytes (bcrypt's effective input limit), which restores the bcrypt 4 behaviour
that passlib relies on. That alone is enough; passlib's ``detect_wrap_bug`` is a local
function of ``_finalize_backend_mixin`` in 1.7.4 and cannot (and need not) be patched.
"""

from __future__ import annotations

import re
import importlib.metadata
from importlib.metadata import PackageNotFoundError


def _major_version(dist_name: str) -> int | None:
    """
    Return the major version number of an installed distribution.

    The value is derived from ``importlib.metadata.version(dist_name)`` and then
    parsed as the leading numeric component.

    Args:
        dist_name: The distribution name as used by importlib metadata
            (e.g. "passlib", "bcrypt").

    Returns:
        The major version as an integer, or ``None`` if the distribution is not
        installed or the version string cannot be interpreted.
    """
    try:
        v = importlib.metadata.version(dist_name)
    except PackageNotFoundError:
        return None

    # leading digits only: "5.0.1" -> 5, "5rc1" -> 5, "dev" -> None
    match = re.match(r"\d+", v)
    return int(match.group()) if match else None


def _truncate(secret: bytes) -> bytes:
    """Return O(secret) as bytes, cut to bcrypt's effective limit of 72 bytes."""
    return bytes(secret)[:72]


def apply_passlib_bcrypt5_compat(module) -> None:
    """
    Apply runtime patches to make passlib 1.7.4 work with bcrypt 5.x.

    What this does
    -------------
    Patches ``bcrypt.hashpw`` and ``bcrypt.checkpw`` to truncate any password
    input longer than 72 bytes to 72 bytes. This prevents bcrypt 5.x from
    raising ``ValueError`` when passlib runs its internal self-tests.
    The patch is applied only once per Python process.

    Preconditions
    -------------
    This function is a no-op unless:
    - passlib is installed and its major version is 1, and
    - bcrypt is installed and its major version is >= 5.

    Logging
    -------
    The function uses ``module.log(...)`` for diagnostic messages. The passed
    ``module`` is expected to be an AnsibleModule (or a compatible object).

    Important
    ---------
    This patch does not remove bcrypt's effective 72-byte input limit. bcrypt
    inherently only considers the first 72 bytes of a password. The patch
    merely restores the historical "truncate silently" behavior in bcrypt 5.x
    so that older passlib versions keep working.

    Args:
        module: An object providing ``log(str)``. Typically an instance of
            ``ansible.module_utils.basic.AnsibleModule``.

    Returns:
        None. The patch is applied in-place to the imported modules.
    """
    module.log("apply_passlib_bcrypt5_compat()")

    passlib_major = _major_version("passlib")
    bcrypt_major = _major_version("bcrypt")

    module.log(f"  - passlib_major {passlib_major}")
    module.log(f"  - bcrypt_major  {bcrypt_major}")

    if passlib_major != 1 or bcrypt_major is None or bcrypt_major < 5:
        return

    import bcrypt as _bcrypt  # bcrypt package

    if not getattr(_bcrypt, "_passlib_compat_applied", False):
        _orig_hashpw = _bcrypt.hashpw
        _orig_checkpw = _bcrypt.checkpw

        def hashpw(secret: bytes, salt: bytes) -> bytes:
            """
            Wrapper around bcrypt.hashpw that truncates secrets to 72 bytes.

            Args:
                secret: Password bytes to hash.
                salt: bcrypt salt/config blob.

            Returns:
                The bcrypt hash as bytes.
            """
            return _orig_hashpw(_truncate(secret), salt)

        def checkpw(secret: bytes, hashed: bytes) -> bool:
            """
            Wrapper around bcrypt.checkpw that truncates secrets to 72 bytes.

            Args:
                secret: Password bytes to verify.
                hashed: Existing bcrypt hash.

            Returns:
                True if the password matches, otherwise False.
            """
            return _orig_checkpw(_truncate(secret), hashed)

        _bcrypt.hashpw = hashpw  # type: ignore[assignment]
        _bcrypt.checkpw = checkpw  # type: ignore[assignment]
        _bcrypt._passlib_compat_applied = True

        module.log("  - patched bcrypt.hashpw/checkpw for >72 truncation")
