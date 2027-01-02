# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""module_utils/easyrsa.py: EasyRSA, used by the modules easyrsa and openvpn_crl.

The openvpn role calls bodsch.core.easyrsa with ``pki_dir: <openvpn_easyrsa.directory>/pki``
and ``working_dir: <openvpn_easyrsa.directory>``; the directory is configurable
(default /etc/easy-rsa). Checked against easy-rsa 3.2.4: the files land in ``<pki_dir>``.

The fake easyrsa below writes the files a successful command creates into the PKI
directory, like the real one; it writes nothing when asked to fail.
"""

from __future__ import annotations

import os

import pytest

from ansible_collections.bodsch.core.plugins.module_utils.easyrsa import EasyRSA

from ansible_collections.bodsch.core.tests.unit.helpers import FakeModule

# command -> files (relative to the PKI) a successful run creates
CREATES = {
    "init-pki": [],
    "build-ca": ["ca.crt", "private/ca.key"],
    "gen-crl": ["crl.pem"],
    "gen-req": ["reqs/server.req", "private/server.key"],
    "sign-req": ["issued/server.crt"],
    "gen-dh": ["dh.pem"],
}


class FakeEasyRSAModule(FakeModule):
    def __init__(self, pki, fail=()):
        super().__init__({"force": False})
        self.pki = pki
        self.fail = set(fail)

    def run_command(self, cmd, check_rc=False, **kwargs):
        self.commands.append(cmd)
        command = next(c for c in cmd if c in CREATES)
        if command in self.fail:
            return 1, "", "Easy-RSA error"
        if command == "init-pki":
            os.makedirs(self.pki, exist_ok=True)
        for rel in CREATES[command]:
            path = os.path.join(self.pki, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(command)
        return 0, f"{command} done", ""


def easyrsa(pki, fail=(), **kwargs):
    module = FakeEasyRSAModule(pki, fail)
    kwargs.setdefault("pki_dir", pki)
    ersa = EasyRSA(
        module=module,
        req_cn_ca="Test CA",
        req_cn_server="server",
        ca_keysize=2048,
        dh_keysize=1024,
        **kwargs,
    )
    return ersa, module


STEPS = ["create_pki", "build_ca", "gen_crl", "gen_req", "sign_req", "gen_dh"]


def test_full_run_in_a_custom_directory(tmp_path):
    """With a PKI outside /etc/easy-rsa every step used to fail with rc 3 after a successful command."""
    ersa, _module = easyrsa(str(tmp_path / "easy-rsa" / "pki"))

    for step in STEPS:
        rc, changed, msg = getattr(ersa, step)()
        assert (rc, changed) == (0, True), (step, msg)


def test_second_run_changes_nothing(tmp_path):
    ersa, module = easyrsa(str(tmp_path / "pki"))
    for step in STEPS:
        getattr(ersa, step)()
    module.commands.clear()

    for step in STEPS:
        rc, changed, _msg = getattr(ersa, step)()
        assert (rc, changed) == (0, False), step
    assert module.commands == []


@pytest.mark.parametrize("step, command", [("build_ca", "build-ca"), ("gen_crl", "gen-crl"), ("gen_dh", "gen-dh")])
def test_failed_command_returns_rc_3_with_the_output(tmp_path, step, command):
    ersa, _module = easyrsa(str(tmp_path / "pki"), fail=[command])
    os.makedirs(tmp_path / "pki")

    rc, changed, msg = getattr(ersa, step)()

    assert (rc, changed) == (3, True)
    assert msg == ["Easy-RSA error"]


def test_command_lines(tmp_path):
    ersa, module = easyrsa(str(tmp_path / "pki"))
    for step in STEPS:
        getattr(ersa, step)()

    assert module.commands == [
        ["/usr/bin/easyrsa", "init-pki"],
        ["/usr/bin/easyrsa", "--batch", "--req-cn=Test CA", "--keysize=2048", "build-ca", "nopass"],
        ["/usr/bin/easyrsa", "gen-crl"],
        # the server request carries the server CN, not the CA CN
        ["/usr/bin/easyrsa", "--batch", "--req-cn=server", "gen-req", "server", "nopass"],
        ["/usr/bin/easyrsa", "--batch", "sign-req", "server", "server"],
        ["/usr/bin/easyrsa", "--keysize=1024", "gen-dh"],
    ]


def test_default_ca_keysize_is_4096(tmp_path):
    """The default used to be 4086 (typo)."""
    module = FakeEasyRSAModule(str(tmp_path / "pki"))
    ersa = EasyRSA(module=module, pki_dir=str(tmp_path / "pki"), req_cn_ca="CA")
    ersa.build_ca()
    assert "--keysize=4096" in module.commands[0]


def test_without_pki_dir_the_default_pki_is_used(tmp_path, monkeypatch):
    """No pki_dir (openvpn_crl before it passed one): checks use <easyrsa_directory>/pki."""
    module = FakeEasyRSAModule(str(tmp_path / "pki"))
    ersa = EasyRSA(module=module)
    assert ersa.pki_dir == ""

    monkeypatch.setattr(ersa, "easyrsa_directory", str(tmp_path))
    rc, changed, _msg = ersa.gen_crl()

    assert (rc, changed) == (0, True)
    assert ersa.validate_crl() is True


# --- caller: openvpn_crl state=renew -------------------------------------------------


def test_openvpn_crl_renew_uses_its_pki_dir(tmp_path, monkeypatch):
    """openvpn_crl documents the CRL at <pki_dir>/crl.pem but did not hand pki_dir to EasyRSA,
    so a renewal in a custom PKI reported failed (rc 3) after easyrsa had written the CRL."""
    from ansible_collections.bodsch.core.plugins.modules.openvpn_crl import OpenVPNCrl

    monkeypatch.chdir(tmp_path)  # renew_crl changes into working_dir; restore afterwards
    pki = tmp_path / "easy-rsa" / "pki"
    pki.mkdir(parents=True)
    (pki / "crl.pem").write_text("old")

    module = FakeEasyRSAModule(str(pki))
    module.params.update(
        state="renew", pki_dir=str(pki), working_dir=str(pki), list_revoked_certificates=False,
        warn_for_expire=True, expire_in_days=10, force=True,
    )

    result = OpenVPNCrl(module).renew_crl()

    assert result == {"failed": False, "changed": True, "msg": "crl.pem were successfully created."}
    assert (pki / "crl.pem").read_text() == "gen-crl"
