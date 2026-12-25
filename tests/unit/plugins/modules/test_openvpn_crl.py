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
