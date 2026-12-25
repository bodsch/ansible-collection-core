# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core module_utils/crypto_utils"""

from __future__ import annotations

import datetime
import importlib

import pytest

from ansible_collections.bodsch.core.tests.unit.helpers import blocked_imports

MODULE = "ansible_collections.bodsch.core.plugins.module_utils.crypto_utils"


def _make_crl_pem():
    """Build a real CRL with one revoked serial through cryptography itself."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test CA")])
    now = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
    revoked = (x509.RevokedCertificateBuilder()
               .serial_number(4711)
               .revocation_date(now)
               .build())
    crl = (x509.CertificateRevocationListBuilder()
           .issuer_name(issuer)
           .last_update(now)
           .next_update(now + datetime.timedelta(days=30))
           .add_revoked_certificate(revoked)
           .sign(key, hashes.SHA256()))
    return crl.public_bytes(serialization.Encoding.PEM)


def test_imports_without_cryptography_and_reports_it():
    with blocked_imports(("cryptography",)):
        mod = importlib.import_module(MODULE)
        assert mod.HAS_CRYPTOGRAPHY is False
        assert "cryptography" in mod.CRYPTOGRAPHY_IMPORT_ERROR


def test_time_helpers_work_without_cryptography():
    with blocked_imports(("cryptography",)):
        mod = importlib.import_module(MODULE)
        assert mod.get_relative_time_option("20260101000000Z", "x") == datetime.datetime(2026, 1, 1)


@pytest.mark.parametrize("call", ["crl", "certificate"])
def test_parsing_without_cryptography_raises_clear_error(call):
    with blocked_imports(("cryptography",)):
        mod = importlib.import_module(MODULE)
        with pytest.raises(mod.OpenSSLObjectError, match="cryptography"):
            if call == "crl":
                mod.get_crl_info(None, b"irrelevant")
            else:
                mod.CertificateInfoRetrieval(content=b"irrelevant")


def test_crl_info_with_cryptography():
    mod = importlib.import_module(MODULE)
    assert mod.HAS_CRYPTOGRAPHY is True

    info = mod.get_crl_info(None, _make_crl_pem(), list_revoked_certificates=True)

    assert info["format"] == "pem"
    assert info["last_update"] == "20260101000000Z"
    assert info["next_update"] == "20260131000000Z"
    assert [int(str(r["serial_number"])) for r in info["revoked_certificates"]] == [4711]
