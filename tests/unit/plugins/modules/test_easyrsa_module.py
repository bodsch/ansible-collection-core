# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.easyrsa through main(): argspec, defaults, step order, force.

The easyrsa binary is faked at run_command level: each command creates the files the
real easy-rsa 3.2 creates (see module_utils/test_easyrsa.py for the step logic).
"""

from __future__ import annotations

import importlib
import os

import pytest
from ansible.module_utils import basic

from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main

MODULE = "ansible_collections.bodsch.core.plugins.modules.easyrsa"

CREATES = {
    "init-pki": [],
    "build-ca": ["ca.crt", "private/ca.key"],
    "gen-crl": ["crl.pem"],
    "gen-req": ["reqs/vpn.req", "private/vpn.key"],
    "sign-req": ["issued/vpn.crt"],
    "gen-dh": ["dh.pem"],
}
ORDER = list(CREATES)


@pytest.fixture
def easyrsa_bin(monkeypatch):
    calls = []
    fail = set()

    def run_command(self, cmd, check_rc=False, **kwargs):
        calls.append(cmd)
        step = next(c for c in cmd if c in CREATES)
        if step in fail:
            return 1, "", "easy-rsa error"
        pki = self.params["pki_dir"]
        os.makedirs(pki, exist_ok=True)
        for rel in CREATES[step]:
            path = os.path.join(pki, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(step)
        return 0, "", ""

    monkeypatch.setattr(basic.AnsibleModule, "get_bin_path", lambda self, name, required=False, opt_dirs=None: f"/usr/bin/{name}")
    monkeypatch.setattr(basic.AnsibleModule, "run_command", run_command)
    run_command.calls = calls
    run_command.fail = fail
    return run_command


def run(tmp_path, **args):
    values = dict(pki_dir=str(tmp_path / "pki"), working_dir=str(tmp_path), req_cn_ca="Example CA", req_cn_server="vpn")
    values.update(args)
    values = {k: v for k, v in values.items() if v is not None}  # None = option left out
    return run_module_main(importlib.import_module(MODULE), values)


def steps(result):
    return [next(iter(entry)) for entry in result.result["state"]]


def test_full_run_then_unchanged(tmp_path, easyrsa_bin):
    first = run(tmp_path)
    second = run(tmp_path)

    assert not first.failed and first.result["changed"] is True
    assert steps(first) == ORDER
    assert second.result["changed"] is False and len(easyrsa_bin.calls) == len(ORDER)


def test_default_key_sizes(tmp_path, easyrsa_bin):
    """Without ca_keysize the module passed None on, so easy-rsa built a 2048 bit CA."""
    run(tmp_path)
    build_ca = next(c for c in easyrsa_bin.calls if "build-ca" in c)
    gen_dh = next(c for c in easyrsa_bin.calls if "gen-dh" in c)
    assert "--keysize=4096" in build_ca
    assert "--keysize=2048" in gen_dh


def test_explicit_key_sizes(tmp_path, easyrsa_bin):
    run(tmp_path, ca_keysize=3072, dh_keysize=4096)
    assert "--keysize=3072" in next(c for c in easyrsa_bin.calls if "build-ca" in c)
    assert "--keysize=4096" in next(c for c in easyrsa_bin.calls if "gen-dh" in c)


def test_stops_at_the_first_failed_step(tmp_path, easyrsa_bin):
    easyrsa_bin.fail.add("gen-req")
    result = run(tmp_path)
    assert result.failed
    assert steps(result) == ORDER[:ORDER.index("gen-req") + 1]
    # without msg Ansible only showed "Module failed: Unknown error."
    assert "gen-req" in result.result["msg"]


def test_req_cn_server_is_required(tmp_path, easyrsa_bin):
    """Without it the module ran `easyrsa gen-req None` (or crashed on a None argument)."""
    result = run(tmp_path, req_cn_server=None)
    assert result.failed and "req_cn_server" in result.result["msg"]
    assert easyrsa_bin.calls == []


def test_new_ca_needs_req_cn_ca(tmp_path, easyrsa_bin):
    """Without req_cn_ca a new CA was built with the common name 'None'."""
    result = run(tmp_path, req_cn_ca=None)
    assert result.result["failed"] is True
    assert "req_cn_ca" in result.result["state"][-1]["build-ca"]["msg"]
    assert not any("build-ca" in c for c in easyrsa_bin.calls)


def test_existing_ca_needs_no_req_cn_ca(tmp_path, easyrsa_bin):
    run(tmp_path)
    result = run(tmp_path, req_cn_ca=None)
    assert not result.result["failed"] and result.result["changed"] is False


def test_force_rebuilds_the_pki(tmp_path, easyrsa_bin):
    run(tmp_path)
    marker = tmp_path / "pki" / "old-file"
    marker.write_text("x")
    result = run(tmp_path, force=True)
    assert result.result["changed"] is True and not marker.exists()


def test_check_mode_predicts_the_missing_steps(tmp_path, easyrsa_bin):
    """The module was skipped with --check."""
    result = run(tmp_path, _ansible_check_mode=True)
    assert not result.failed and result.result["changed"] is True
    assert easyrsa_bin.calls == [] and not (tmp_path / "pki").exists()
    assert [s for s in steps(result) if result.result["state"][steps(result).index(s)][s]["changed"]] == ORDER


def test_check_mode_after_a_full_run(tmp_path, easyrsa_bin):
    run(tmp_path)
    os.remove(tmp_path / "pki" / "dh.pem")
    calls = len(easyrsa_bin.calls)
    result = run(tmp_path, _ansible_check_mode=True)
    assert result.result["changed"] is True and len(easyrsa_bin.calls) == calls
    changed = [name for entry in result.result["state"] for name, step in entry.items() if step["changed"]]
    assert changed == ["gen-dh"]
    assert run(tmp_path).result["changed"] is True
    assert run(tmp_path, _ansible_check_mode=True).result["changed"] is False


def test_check_mode_force_keeps_the_pki(tmp_path, easyrsa_bin):
    run(tmp_path)
    result = run(tmp_path, force=True, _ansible_check_mode=True)
    assert result.result["changed"] is True and (tmp_path / "pki" / "ca.crt").exists()


def test_check_mode_new_ca_without_req_cn_ca_fails(tmp_path, easyrsa_bin):
    result = run(tmp_path, req_cn_ca=None, _ansible_check_mode=True)
    assert result.failed and "req_cn_ca" in result.result["msg"]
