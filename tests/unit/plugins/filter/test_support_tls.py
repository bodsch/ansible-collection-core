# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.support_tls and tls_directory filters (plugins/filter/support_tls.py)

Same contract as the copy in bodsch.certs: tls_directory returns the one directory that
holds ca_file, cert_file and key_file, otherwise None; support_tls is a configuration
check only. Used by bodsch.cloud's collabora role: ``collabora_config | bodsch.core.support_tls``.
"""

from __future__ import annotations

import pytest

from ansible_collections.bodsch.core.plugins.filter.support_tls import FilterModule


def support_tls(data):
    return FilterModule().filters()["support_tls"](data)


def tls_directory(data):
    return FilterModule().filters()["tls_directory"](data)


def ssl(**kw):
    base = {
        "enabled": True,
        "ca_file": "/etc/coolwsd/ca-chain.cert.pem",
        "cert_file": "/etc/coolwsd/cert.pem",
        "key_file": "/etc/coolwsd/key.pem",
    }
    base.update(kw)
    return {"ssl": base}


def test_support_tls_complete_config():
    assert support_tls(ssl()) is True


@pytest.mark.parametrize("key", ["enabled", "ca_file", "cert_file", "key_file"])
def test_support_tls_needs_every_key(key):
    assert support_tls(ssl(**{key: ""})) is False


@pytest.mark.parametrize("data", [{}, {"ssl": None}, {"ssl": "yes"}, None, "x"])
def test_support_tls_invalid_or_missing_section_is_false(data):
    assert support_tls(data) is False


def test_tls_directory_common_directory():
    assert tls_directory(ssl()) == "/etc/coolwsd"


def test_tls_directory_different_directories_is_none():
    """Used to raise UnboundLocalError ('result' was never assigned)."""
    assert tls_directory(ssl(key_file="/etc/ssl/private/key.pem")) is None


def test_tls_directory_missing_file_is_none():
    """Used to raise UnboundLocalError."""
    assert tls_directory(ssl(ca_file=None)) is None


@pytest.mark.parametrize("data", [{}, {"ssl": None}, None, "x"])
def test_tls_directory_invalid_input_is_none(data):
    assert tls_directory(data) is None


def test_tls_directory_does_not_need_enabled():
    assert tls_directory(ssl(enabled=False)) == "/etc/coolwsd"
