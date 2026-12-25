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


# --- time APIs: no deprecated calls, same results, old cryptography still works -------

def _make_cert_pem(not_before, not_after):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test.example.org")])
    cert = (x509.CertificateBuilder()
            .subject_name(name).issuer_name(name)
            .public_key(key.public_key())
            .serial_number(1)
            .not_valid_before(not_before).not_valid_after(not_after)
            .sign(key, hashes.SHA256()))
    return cert.public_bytes(serialization.Encoding.PEM)


UTC = datetime.timezone.utc


def test_crl_info_uses_no_deprecated_time_api():
    import warnings

    mod = importlib.import_module(MODULE)
    pem = _make_crl_pem()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        info = mod.get_crl_info(None, pem, list_revoked_certificates=True)

    assert info["last_update"] == "20260101000000Z"
    assert info["next_update"] == "20260131000000Z"
    assert info["revoked_certificates"][0]["revocation_date"] == "20260101000000Z"


@pytest.mark.parametrize("not_after, expired", [
    (datetime.datetime(2020, 6, 1, tzinfo=UTC), True),
    (datetime.datetime(2099, 6, 1, tzinfo=UTC), False),
])
def test_certificate_info_uses_no_deprecated_time_api(not_after, expired):
    import warnings

    mod = importlib.import_module(MODULE)
    pem = _make_cert_pem(datetime.datetime(2020, 1, 1, tzinfo=UTC), not_after)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        info = mod.CertificateInfoRetrieval(content=pem, valid_at={"then": "20200301000000Z"}).get_info()

    assert info["not_before"] == "20200101000000Z"
    assert info["not_after"] == not_after.strftime("%Y%m%d%H%M%SZ")
    assert info["expired"] is expired
    assert info["valid_at"] == {"then": True}


def test_relative_time_uses_no_deprecated_time_api():
    import warnings

    mod = importlib.import_module(MODULE)
    before = datetime.datetime.now(UTC).replace(tzinfo=None)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        value = mod.get_relative_time_option("+1d", "x")
    after = datetime.datetime.now(UTC).replace(tzinfo=None)

    assert value.tzinfo is None, "without with_timezone the result stays naive UTC, as before"
    assert before + datetime.timedelta(days=1) <= value <= after + datetime.timedelta(days=1)


class _OldCryptographyCrl:
    """A CRL as cryptography < 42 returns it: naive UTC datetimes, no *_utc properties.

    Debian 12 ships cryptography 38 and Ubuntu 22.04 ships 3.4.8.
    """

    last_update = datetime.datetime(2026, 1, 1)
    next_update = None
    signature_hash_algorithm = None
    issuer = []

    def __iter__(self):
        return iter([])


def test_crl_info_with_old_cryptography_objects(monkeypatch):
    mod = importlib.import_module(MODULE)
    monkeypatch.setattr(mod, "_load_crl_from_bytes", lambda data: (_OldCryptographyCrl(), "pem"))

    info = mod.get_crl_info(None, b"irrelevant", list_revoked_certificates=True)

    assert info["last_update"] == "20260101000000Z"
    assert info["next_update"] is None
    assert info["revoked_certificates"] == []


# --- public key fingerprints -----------------------------------------------------------

def _spki_fingerprint(pem, algorithm):
    """Reference value, computed with hashlib: hash over the DER SubjectPublicKeyInfo."""
    import hashlib

    from cryptography import x509
    from cryptography.hazmat.primitives import serialization

    spki = x509.load_pem_x509_certificate(pem).public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return ":".join(f"{b:02x}" for b in hashlib.new(algorithm, spki).digest())


def test_public_key_fingerprints():
    mod = importlib.import_module(MODULE)
    pem = _make_cert_pem(datetime.datetime(2020, 1, 1, tzinfo=UTC), datetime.datetime(2099, 1, 1, tzinfo=UTC))

    info = mod.CertificateInfoRetrieval(content=pem).get_info()

    pk = info["public_key_fingerprints"]
    assert sorted(pk) == ["sha1", "sha224", "sha256", "sha384", "sha512"]
    for algorithm, value in pk.items():
        assert value == _spki_fingerprint(pem, algorithm), algorithm
    assert pk["sha256"] != info["fingerprints"]["sha256"], "key fingerprint is not the certificate fingerprint"


def test_preferred_public_key_fingerprint_is_sha256():
    mod = importlib.import_module(MODULE)
    pem = _make_cert_pem(datetime.datetime(2020, 1, 1, tzinfo=UTC), datetime.datetime(2099, 1, 1, tzinfo=UTC))

    info = mod.CertificateInfoRetrieval(content=pem).get_info(prefer_one_fingerprint=True)

    assert info["public_key_fingerprint"] == _spki_fingerprint(pem, "sha256")
    assert info["fingerprint"] == info["fingerprints"]["sha256"]


def test_same_key_same_fingerprint_across_certificates():
    """Renewing a certificate with the same key keeps the public key fingerprint."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    mod = importlib.import_module(MODULE)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "renewed.example.org")])

    def cert(serial):
        return (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(serial)
                .not_valid_before(datetime.datetime(2020, 1, 1, tzinfo=UTC))
                .not_valid_after(datetime.datetime(2099, 1, 1, tzinfo=UTC))
                .sign(key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM))

    first = mod.CertificateInfoRetrieval(content=cert(1)).get_info()
    second = mod.CertificateInfoRetrieval(content=cert(2)).get_info()

    assert first["fingerprints"]["sha256"] != second["fingerprints"]["sha256"]
    assert first["public_key_fingerprints"] == second["public_key_fingerprints"]
