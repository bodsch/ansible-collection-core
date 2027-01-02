# -*- coding: utf-8 -*-

# (c) 2022-2026, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""
PEM certificate blocks as text.

Plain string handling, no cryptography needed: used to inline a client certificate
into an OpenVPN .ovpn file (modules openvpn and openvpn_ovpn).
"""

from __future__ import absolute_import, division, print_function

BEGIN = "-----BEGIN CERTIFICATE-----"
END = "-----END CERTIFICATE-----"


def extract_certificates(text):
    """
    Return every PEM certificate block of ``text``, in order.

    Each block runs from its BEGIN line to its END line, both included, with the
    line endings of the input. Text outside the blocks (e.g. the human readable
    part Easy-RSA writes in front of the certificate) is ignored.

    Raises:
        ValueError: a BEGIN line inside a block, an END line without BEGIN, or a
            block that is not terminated.
    """
    certs = []
    content = None

    for line in text.splitlines(True):
        if BEGIN in line:
            if content is not None:
                raise ValueError("BEGIN CERTIFICATE found inside a certificate block")
            content = line
        elif END in line:
            if content is None:
                raise ValueError("END CERTIFICATE found without BEGIN CERTIFICATE")
            certs.append(content + line)
            content = None
        elif content is not None:
            content += line

    if content is not None:
        raise ValueError("certificate block is not terminated")

    return certs


def first_certificate(path):
    """
    Return the first PEM certificate of the file ``path``, without the trailing newline.

    Raises:
        ValueError: the file is malformed or holds no certificate; the message
            names the file.
    """
    with open(path, "r") as fh:
        text = fh.read()

    try:
        certs = extract_certificates(text)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc

    if not certs:
        raise ValueError(f"{path}: no certificate found")

    return certs[0].rstrip("\n")
