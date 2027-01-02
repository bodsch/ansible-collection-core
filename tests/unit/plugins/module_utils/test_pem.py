# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core module_utils/pem: PEM certificate blocks as text (no cryptography needed)."""

from __future__ import annotations

import pytest

from ansible_collections.bodsch.core.plugins.module_utils.pem import (
    extract_certificates,
    first_certificate,
)

A = "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"
B = "-----BEGIN CERTIFICATE-----\nBBBB\n-----END CERTIFICATE-----\n"


def test_single_certificate_with_text_around():
    text = "Certificate:\n    Data: ...\n" + A + "trailing\n"
    assert extract_certificates(text) == [A]


def test_several_certificates_in_order():
    assert extract_certificates(A + B) == [A, B]


def test_no_certificate():
    assert extract_certificates("nothing here\n") == []


@pytest.mark.parametrize(
    "text, reason",
    [
        ("-----BEGIN CERTIFICATE-----\nAAAA\n", "not terminated"),
        ("AAAA\n-----END CERTIFICATE-----\n", "without"),
        ("-----BEGIN CERTIFICATE-----\n" + A, "inside"),
    ],
)
def test_malformed_text_raises_value_error(text, reason):
    with pytest.raises(ValueError, match=reason):
        extract_certificates(text)


def test_first_certificate_reads_the_file(tmp_path):
    path = tmp_path / "c.crt"
    path.write_text(A + B)
    assert first_certificate(str(path)) == A.rstrip("\n")


def test_first_certificate_without_certificate_names_the_file(tmp_path):
    path = tmp_path / "empty.crt"
    path.write_text("")
    with pytest.raises(ValueError, match="empty.crt"):
        first_certificate(str(path))


def test_first_certificate_malformed_names_the_file(tmp_path):
    path = tmp_path / "bad.crt"
    path.write_text("-----BEGIN CERTIFICATE-----\n")
    with pytest.raises(ValueError, match="bad.crt"):
        first_certificate(str(path))
