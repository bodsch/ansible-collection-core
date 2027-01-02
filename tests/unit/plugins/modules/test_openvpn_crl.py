# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.openvpn_crl"""

from __future__ import annotations

import importlib

from ansible_collections.bodsch.core.tests.unit.helpers import (
    blocked_imports,
    run_module_main,
)

MODULE = "ansible_collections.bodsch.core.plugins.modules.openvpn_crl"


def test_status_without_cryptography_fails_with_install_hint(tmp_path):
    """Reading the CRL needs cryptography: say what to install instead of a traceback."""
    (tmp_path / "crl.pem").write_bytes(b"-----BEGIN X509 CRL-----\n")

    with blocked_imports(("cryptography",)):
        module = importlib.import_module(MODULE)
        result = run_module_main(module, {"state": "status", "pki_dir": str(tmp_path)})

    assert result.failed
    assert "Failed to import the required Python library (cryptography)" in result.result["msg"]
    assert result.result.get("exception")


def test_renew_does_not_need_cryptography(tmp_path, monkeypatch):
    """Renewing goes through Easy-RSA only, so a missing cryptography must not block it."""
    with blocked_imports(("cryptography",)):
        module = importlib.import_module(MODULE)
        monkeypatch.setattr(module.OpenVPNCrl, "run", lambda self: {"changed": True, "failed": False})
        result = run_module_main(module, {"state": "renew", "pki_dir": str(tmp_path)})

    assert not result.failed, result.result
    assert result.result["changed"] is True


# --- status and renew with real CRLs -------------------------------------------------

import datetime as _dt  # noqa: E402
import os  # noqa: E402

import pytest  # noqa: E402

from ansible.module_utils import basic  # noqa: E402

cryptography = pytest.importorskip("cryptography")

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402


def write_crl(path, next_update_days=30, revoked_serials=()):
    key = ec.generate_private_key(ec.SECP256R1())
    now = _dt.datetime.now(_dt.timezone.utc)
    builder = (
        x509.CertificateRevocationListBuilder()
        .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test CA")]))
        .last_update(now - _dt.timedelta(days=1))
        .next_update(now + _dt.timedelta(days=next_update_days))
    )
    for serial in revoked_serials:
        builder = builder.add_revoked_certificate(
            x509.RevokedCertificateBuilder().serial_number(serial).revocation_date(now).build()
        )
    path.write_bytes(builder.sign(key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM))


def status(tmp_path, **args):
    return run_module_main(importlib.import_module(MODULE), dict({"state": "status", "pki_dir": str(tmp_path)}, **args))


@pytest.mark.parametrize("days, expired", [(30, False), (5, True)])
def test_status_expiry(tmp_path, days, expired):
    write_crl(tmp_path / "crl.pem", next_update_days=days)
    result = status(tmp_path, expire_in_days=10)
    assert not result.failed, result.result
    assert result.result["expired"] is expired
    assert result.result.get("warn", False) is expired


def test_status_lists_revoked_certificates(tmp_path):
    write_crl(tmp_path / "crl.pem", revoked_serials=(4711, 815))
    result = status(tmp_path, list_revoked_certificates=True)
    assert sorted(int(str(c["serial_number"])) for c in result.result["revoked_certificates"]) == [815, 4711]


def test_crl_without_next_update_is_not_expired():
    """nextUpdate is optional in a CRL (cryptography cannot build one without it, so the
    method is called directly); None - datetime raised a TypeError."""
    from ansible_collections.bodsch.core.tests.unit.helpers import FakeModule

    module = importlib.import_module(MODULE)
    crl = module.OpenVPNCrl(FakeModule({"state": "status", "pki_dir": "/x", "working_dir": None,
                                        "list_revoked_certificates": False, "warn_for_expire": True,
                                        "expire_in_days": 10}))
    assert crl.expired(None) is False


def test_status_missing_crl_names_the_file(tmp_path):
    result = status(tmp_path)
    assert result.result["failed"] is True and str(tmp_path / "crl.pem") in result.result["msg"]


@pytest.fixture
def easyrsa(monkeypatch):
    """gen-crl writes <pki>/crl.pem, or fails when `fail` is set."""
    state = {"fail": False}

    def run_command(self, cmd, *args, **kwargs):
        if state["fail"]:
            return 1, "", "easy-rsa: gen-crl failed"
        with open(os.path.join(self.params["pki_dir"], "crl.pem"), "w") as f:
            f.write("NEW CRL")
        return 0, "", ""

    monkeypatch.setattr(basic.AnsibleModule, "get_bin_path", lambda self, name, *a, **kw: f"/usr/bin/{name}")
    monkeypatch.setattr(basic.AnsibleModule, "run_command", run_command)
    return state


def renew(tmp_path, **args):
    return run_module_main(importlib.import_module(MODULE),
                           dict({"state": "renew", "pki_dir": str(tmp_path), "working_dir": str(tmp_path)}, **args))


def test_renew_replaces_the_crl(tmp_path, easyrsa):
    (tmp_path / "crl.pem").write_text("OLD CRL")
    result = renew(tmp_path)
    assert not result.failed and result.result["changed"] is True
    assert (tmp_path / "crl.pem").read_text() == "NEW CRL"


def test_failed_renew_keeps_the_old_crl(tmp_path, easyrsa):
    """crl.pem was deleted before gen-crl: after a failure OpenVPN (crl-verify) rejected every client."""
    (tmp_path / "crl.pem").write_text("OLD CRL")
    easyrsa["fail"] = True
    result = renew(tmp_path)
    assert result.result["failed"] is True
    assert (tmp_path / "crl.pem").read_text() == "OLD CRL"


@pytest.mark.parametrize("days, args, renewed", [
    (60, {}, False),                          # valid long enough: renew_before_days defaults to 30
    (10, {}, True),                           # due
    (-1, {}, True),                           # already expired
    (60, {"renew_before_days": 90}, True),
    (60, {"force": True}, True),              # force renews always (the openvpn role uses it)
])
def test_renew_only_when_due(tmp_path, easyrsa, days, args, renewed):
    """renew regenerated the CRL on every run and always reported changed; force had no effect."""
    write_crl(tmp_path / "crl.pem", next_update_days=days)
    result = renew(tmp_path, **args)
    assert not result.failed, result.result
    assert result.result["changed"] is renewed
    assert ((tmp_path / "crl.pem").read_text() == "NEW CRL") is renewed


def test_renew_creates_a_missing_crl(tmp_path, easyrsa):
    result = renew(tmp_path)
    assert result.result["changed"] is True and (tmp_path / "crl.pem").read_text() == "NEW CRL"
