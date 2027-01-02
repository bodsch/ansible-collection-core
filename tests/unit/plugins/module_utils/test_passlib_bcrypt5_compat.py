# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""module_utils/passlib_bcrypt5_compat.py, used by bodsch.auth htpasswd before importing passlib.

passlib 1.7.4 runs a bcrypt self-test with a secret longer than 72 bytes; bcrypt >= 5 raises
ValueError for that. The fix truncates in bcrypt.hashpw/checkpw. In passlib 1.7.4
``detect_wrap_bug`` is a local function of ``_finalize_backend_mixin``, so it cannot be
patched from outside; the bcrypt wrappers alone make passlib work (checked against the
real libraries, see test_real_passlib_with_bcrypt5).
"""

from __future__ import annotations

import sys
import types
from importlib.metadata import PackageNotFoundError

import pytest

from ansible_collections.bodsch.core.plugins.module_utils import passlib_bcrypt5_compat as compat

from ansible_collections.bodsch.core.tests.unit.helpers import FakeModule


def fake_versions(monkeypatch, **versions):
    def version(name):
        if versions.get(name) is None:
            raise PackageNotFoundError(name)
        return versions[name]

    monkeypatch.setattr(compat.importlib.metadata, "version", version)


@pytest.fixture
def fake_bcrypt(monkeypatch):
    """A bcrypt 5 stand-in: like the real one it rejects secrets longer than 72 bytes."""
    module = types.ModuleType("bcrypt")
    module.calls = []

    def hashpw(secret, salt):
        if len(secret) > 72:
            raise ValueError("password cannot be longer than 72 bytes")
        module.calls.append(("hashpw", secret))
        return b"hash:" + secret

    def checkpw(secret, hashed):
        if len(secret) > 72:
            raise ValueError("password cannot be longer than 72 bytes")
        module.calls.append(("checkpw", secret))
        return hashed == b"hash:" + secret

    module.hashpw, module.checkpw = hashpw, checkpw
    monkeypatch.setitem(sys.modules, "bcrypt", module)
    return module


@pytest.mark.parametrize(
    "raw, expected",
    [("5.0.0", 5), ("4.3.0", 4), ("1.7.4", 1), ("5", 5), ("5rc1", 5), ("12.1", 12), ("dev", None)],
)
def test_major_version(monkeypatch, raw, expected):
    """'5rc1' used to become 51 (all digits of the first segment joined)."""
    fake_versions(monkeypatch, bcrypt=raw)
    assert compat._major_version("bcrypt") == expected


def test_major_version_not_installed(monkeypatch):
    fake_versions(monkeypatch)
    assert compat._major_version("bcrypt") is None


def test_bcrypt5_wrappers_truncate_to_72_bytes(monkeypatch, fake_bcrypt):
    fake_versions(monkeypatch, passlib="1.7.4", bcrypt="5.0.0")

    compat.apply_passlib_bcrypt5_compat(FakeModule({}))

    hashed = fake_bcrypt.hashpw(b"x" * 100, b"salt")
    assert hashed == b"hash:" + b"x" * 72
    assert fake_bcrypt.checkpw(bytearray(b"x" * 100), hashed) is True
    assert fake_bcrypt.checkpw(b"short", hashed) is False


def test_patch_is_applied_only_once(monkeypatch, fake_bcrypt):
    fake_versions(monkeypatch, passlib="1.7.4", bcrypt="5.0.0")

    compat.apply_passlib_bcrypt5_compat(FakeModule({}))
    first = fake_bcrypt.hashpw
    compat.apply_passlib_bcrypt5_compat(FakeModule({}))

    assert fake_bcrypt.hashpw is first


@pytest.mark.parametrize(
    "versions",
    [
        {"passlib": "1.7.4", "bcrypt": "4.3.0"},  # bcrypt < 5 truncates by itself
        {"passlib": None, "bcrypt": "5.0.0"},  # no passlib (or the libpass fork)
        {"passlib": "1.7.4", "bcrypt": None},
        {"passlib": "2.0.0", "bcrypt": "5.0.0"},  # documented: only passlib 1.x
    ],
)
def test_no_patch_outside_passlib1_with_bcrypt5(monkeypatch, fake_bcrypt, versions):
    fake_versions(monkeypatch, **versions)
    original = fake_bcrypt.hashpw

    compat.apply_passlib_bcrypt5_compat(FakeModule({}))

    assert fake_bcrypt.hashpw is original


def test_real_passlib_with_bcrypt5():
    """End to end against the real libraries, where they are installed."""
    passlib = pytest.importorskip("passlib")
    bcrypt = pytest.importorskip("bcrypt")
    if not passlib.__version__.startswith("1.") or int(bcrypt.__version__.split(".")[0]) < 5:
        pytest.skip("needs passlib 1.x with bcrypt >= 5")

    compat.apply_passlib_bcrypt5_compat(FakeModule({}))

    from passlib.hash import bcrypt as pl_bcrypt

    hashed = pl_bcrypt.hash("secret")
    assert pl_bcrypt.verify("secret", hashed)
    assert not pl_bcrypt.verify("wrong", hashed)
