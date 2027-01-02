# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.openvpn_client_certificate with a temp PKI and a temp HOME (checksum cache).

easyrsa is faked at run_command level and behaves like easy-rsa 3.2:
build-client-full creates req/key/crt, revoke moves them out of reqs/private/issued.
"""

from __future__ import annotations

import os

import pytest

from ansible_collections.bodsch.core.plugins.modules import openvpn_client_certificate as occ
from ansible_collections.bodsch.core.plugins.modules.openvpn_client_certificate import OpenVPNClientCertificate

from ansible_collections.bodsch.core.tests.unit.helpers import FakeModule

FILES = ("reqs/{}.req", "private/{}.key", "issued/{}.crt")


class EasyRSAModule(FakeModule):
    def __init__(self, params):
        super().__init__(dict({"force": False, "working_dir": None}, **params))

    def run_command(self, cmd, check_rc=False, **kwargs):
        self.commands.append(cmd)
        action = cmd[2] if cmd[1] == "--batch" else cmd[1]
        if action == "build-client-full":
            for rel in FILES:
                path = os.path.join("pki", rel.format(cmd[3]))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w") as f:
                    f.write(f"{rel} {len(self.commands)}")
        elif action == "revoke":
            for rel in FILES:
                os.remove(os.path.join("pki", rel.format(cmd[3])))
        return 0, "", ""


@pytest.fixture
def pki(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "keep").mkdir(parents=True)
    work = tmp_path / "easy-rsa"
    (work / "pki").mkdir(parents=True)
    monkeypatch.setattr(occ.Path, "home", staticmethod(lambda: home))
    monkeypatch.chdir(tmp_path)
    return work, home


def run(pki, clients, **params):
    work, _home = pki
    module = EasyRSAModule(dict({"clients": clients, "working_dir": str(work)}, **params))
    return module, OpenVPNClientCertificate(module).run()


def actions(module):
    return [c[2] if c[1] == "--batch" else c[1] for c in module.commands]


def test_create_then_unchanged(pki):
    module, first = run(pki, [{"name": "alice", "roadrunner": True}])
    _module, second = run(pki, [{"name": "alice"}])

    assert first["changed"] is True and not first["failed"]
    assert actions(module) == ["build-client-full"]
    assert second["changed"] is False
    assert (pki[1] / ".ansible" / "cache" / "openvpn" / "alice" / "crt.sha256").exists()


def test_changed_key_is_reported(pki):
    run(pki, [{"name": "alice"}])
    (pki[0] / "pki" / "private" / "alice.key").write_text("other")
    _module, result = run(pki, [{"name": "alice"}])
    assert result["failed"] is True
    assert "alice.key has changed" in result["state"][0]["alice"]["message"]


def test_revoke_then_unchanged(pki):
    run(pki, [{"name": "alice"}])
    module, first = run(pki, [{"name": "alice", "state": "absent"}])
    _module, second = run(pki, [{"name": "alice", "state": "absent"}])

    assert first["changed"] is True and actions(module) == ["revoke", "gen-crl"]
    assert second["changed"] is False
    assert not (pki[1] / ".ansible" / "cache" / "openvpn" / "alice").exists()


def test_force_recreates(pki):
    run(pki, [{"name": "alice"}])
    module, result = run(pki, [{"name": "alice"}], force=True)
    assert result["changed"] is True
    assert actions(module) == ["revoke", "gen-crl", "build-client-full"]


@pytest.mark.parametrize("name", ["../../..", "..", "a/b", "."])
def test_unsafe_name_is_rejected(pki, name):
    """The name was joined into the cache path: state=absent with '../../..' ran
    shutil.rmtree() on the home directory (once the cache directory existed)."""
    run(pki, [{"name": "carol"}])  # creates ~/.ansible/cache/openvpn
    module, result = run(pki, [{"name": name, "state": "absent"}, {"name": "bob"}])

    assert (pki[1] / "keep").is_dir()
    assert result["failed"] is True
    entry = result["state"][0][name]
    assert entry["failed"] is True and "invalid client name" in entry["message"]
    assert result["state"][1]["bob"]["changed"] is True  # the others are still processed
    assert all(name not in cmd for cmd in module.commands)


def test_invalid_entries_do_not_stop_the_others(pki):
    _module, result = run(pki, [{"state": "present"}, {"name": "x", "state": "gone"}, {"name": "bob"}])
    assert result["failed"] is True
    assert [list(e)[0] for e in result["state"]] == ["<invalid>", "x", "bob"]
    assert result["state"][2]["bob"]["changed"] is True
    assert result["msg"] == "Client certificate operation failed for: <invalid>, x. See state for details."
