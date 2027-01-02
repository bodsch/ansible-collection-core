# (c) 2022-2024, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import os

from ansible.utils.display import Display

display = Display()


def _ssl_section(data):
    """Return the 'ssl' dict of data, or None when data or the section is not a dict."""
    if not isinstance(data, dict):
        return None
    ssl_data = data.get("ssl", {})
    return ssl_data if isinstance(ssl_data, dict) else None


class FilterModule:
    """TLS helpers: support_tls, tls_directory (same contract as in bodsch.certs)."""

    def filters(self):
        return {
            "support_tls": self.support_tls,
            "tls_directory": self.tls_directory,
        }

    def support_tls(self, data):
        """
        True when ``data.ssl`` has ``enabled`` and ``ca_file``, ``cert_file`` and
        ``key_file`` set, otherwise False (also for invalid input).

        A configuration check only: the files are not looked at.

        Example::

            collabora_config:
              ssl:
                enabled: true
                cert_file: /etc/coolwsd/cert.pem
                key_file: /etc/coolwsd/key.pem
                ca_file: /etc/coolwsd/ca-chain.cert.pem

            when: collabora_config | bodsch.core.support_tls
        """
        display.vv(f"bodsch.core.support_tls({data})")

        ssl_data = _ssl_section(data)
        if ssl_data is None:
            return False

        return all(
            ssl_data.get(key)
            for key in ("enabled", "ca_file", "cert_file", "key_file")
        )

    def tls_directory(self, data):
        """
        The directory that holds ``ca_file``, ``cert_file`` and ``key_file`` of
        ``data.ssl``; None when one of them is missing, they are in different
        directories or the input is invalid.

        Example::

            {{ collabora_config | bodsch.core.tls_directory }}  # /etc/coolwsd
        """
        display.vv(f"bodsch.core.tls_directory({data})")

        result = None
        ssl_data = _ssl_section(data)

        if ssl_data is not None:
            files = [ssl_data.get(key) for key in ("ca_file", "cert_file", "key_file")]
            if all(files):
                directories = {os.path.dirname(path) for path in files}
                if len(directories) == 1:
                    result = directories.pop()

        display.vv(f" = {result}")

        return result
