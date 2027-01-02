# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""module_utils/versioned_deployment.py: BinaryDeploy, used by deploy_and_activate_remote
(and through it by the deploy_and_activate action plugin: docker registry/compose,
cloud ical_backup, nginx-ldap-auth, ...).

Runs against real files in a temp dir; only uid/gid changes (which need root) and
getcap/setcap are faked.
"""

from __future__ import annotations

import os
import stat

import pytest

from ansible_collections.bodsch.core.plugins.module_utils import versioned_deployment as vd
from ansible_collections.bodsch.core.plugins.module_utils.versioned_deployment import BinaryDeploy, _CapsValue

from ansible_collections.bodsch.core.tests.unit.helpers import FakeModule


class Exit(Exception):
    def __init__(self, result, failed=False):
        super().__init__(result.get("msg"))
        self.result, self.failed = result, failed


class DeployModule(FakeModule):
    def exit_json(self, **kwargs):
        raise Exit(kwargs)

    def fail_json(self, **kwargs):
        raise Exit(kwargs, failed=True)


@pytest.fixture
def layout(tmp_path):
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "tool").write_bytes(b"#!/bin/sh\necho 1\n")
    (staging / "helper").write_bytes(b"#!/bin/sh\necho h\n")
    bindir = tmp_path / "bin"
    bindir.mkdir()
    return tmp_path, staging, bindir


def params(tmp_path, staging, bindir, **kwargs):
    p = {
        "install_dir": str(tmp_path / "opt" / "tool" / "1.0.0"),
        "link_dir": str(bindir),
        "src_dir": str(staging),
        "copy": True,
        "items": [{"name": "tool"}, {"name": "helper", "link_name": "tool-helper"}],
        "activation_name": None,
        "owner": None,
        "group": None,
        "mode": "0755",
        "cleanup_on_failure": True,
        "check_only": False,
    }
    p.update(kwargs)
    return p


def run(p, check_mode=False):
    with pytest.raises(Exit) as exc:
        BinaryDeploy(DeployModule(p, check_mode=check_mode)).run()
    return exc.value


def test_deploy_copies_sets_mode_and_links(layout):
    tmp_path, staging, bindir = layout
    p = params(*layout)

    result = run(p)

    assert not result.failed, result.result
    assert result.result["changed"] is True
    assert result.result["activated"] is True
    target = os.path.join(p["install_dir"], "tool")
    assert os.readlink(bindir / "tool") == target
    assert os.readlink(bindir / "tool-helper") == os.path.join(p["install_dir"], "helper")
    assert stat.S_IMODE(os.stat(target).st_mode) == 0o755


def test_second_run_is_unchanged(layout):
    p = params(*layout)
    run(p)

    result = run(p)

    assert result.result["changed"] is False
    assert all(not any(v.values()) for v in result.result["details"].values())


def test_check_mode_plans_without_changing(layout):
    tmp_path, staging, bindir = layout
    p = params(*layout)

    result = run(p, check_mode=True)

    assert result.result["changed"] is True  # check mode predicts the change
    assert result.result["needs_update"] is True
    assert result.result["plan"]["tool"] == {"copy": True, "perms": True, "cap": False, "link": True}
    assert not os.path.exists(p["install_dir"])
    assert os.listdir(bindir) == []


def test_setuid_mode_survives_an_ownership_change(layout, monkeypatch):
    """Linux clears setuid/setgid on chown(); the mode used to be set before the owner,
    so mode 4755 together with owner was lost (and every run reported a change)."""
    p = params(*layout, mode="4755", owner="12345")
    monkeypatch.setattr(vd._Identity, "resolve_uid", staticmethod(lambda owner: int(owner) if owner else None))

    def fake_chown(path, uid, gid):
        # kernel behaviour for a non-directory: chown drops the setuid/setgid bits
        mode = stat.S_IMODE(os.stat(path).st_mode)
        os.chmod(path, mode & ~(stat.S_ISUID | stat.S_ISGID))

    monkeypatch.setattr(vd.os, "chown", fake_chown)

    result = run(p)

    assert not result.failed, result.result
    assert stat.S_IMODE(os.stat(os.path.join(p["install_dir"], "tool")).st_mode) == 0o4755


def test_failure_on_an_existing_install_dir_keeps_it(layout):
    """cleanup_on_failure used to remove install_dir even when it already held the active
    version, leaving the activation symlink dangling."""
    tmp_path, staging, bindir = layout
    p = params(*layout)
    run(p)  # version 1.0.0 is installed and active

    p_broken = dict(p, link_dir=str(tmp_path / "missing-bin"))  # symlink creation fails
    result = run(p_broken)

    assert result.failed
    assert os.path.isfile(os.path.join(p["install_dir"], "tool"))
    assert os.path.exists(bindir / "tool")  # still resolves


def test_failure_on_a_new_install_dir_removes_it(layout):
    tmp_path, staging, bindir = layout
    p = params(*layout, link_dir=str(tmp_path / "missing-bin"))

    result = run(p)

    assert result.failed
    assert not os.path.exists(p["install_dir"])


def test_missing_source_fails_before_changing_anything(layout):
    tmp_path, staging, bindir = layout
    p = params(*layout, items=[{"name": "nope"}])

    result = run(p)

    assert result.failed
    assert result.result["msg"] == "source binary missing on remote host"
    assert not os.path.exists(p["install_dir"])


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("cap_net_raw+ep", "cap_net_raw=ep"),
        ("cap_net_raw=pe", "cap_net_raw=ep"),
        ("cap_b=ip, cap_a+e", "cap_a=e,cap_b=ip"),
        ("", ""),
    ],
)
def test_caps_normalize(raw, expected):
    assert _CapsValue.normalize(raw).value == expected


@pytest.mark.parametrize(
    "out",
    ["/x/tool cap_net_bind_service=ep", "/x/tool = cap_net_bind_service+ep", "/x/tool cap_net_bind_service+ep\n"],
)
def test_getcap_output_parsing(out):
    caps = vd._Caps(DeployModule({}))
    assert caps._parse_getcap_output("/x/tool", out).value == "cap_net_bind_service=ep"


def test_check_only_probe_reports_unchanged(layout):
    """The action plugin probes with check_only=true; that probe must not claim a change."""
    p = dict(params(*layout), check_only=True)
    result = run(p)
    assert (result.result["changed"], result.result["needs_update"]) == (False, True)


def test_check_mode_when_up_to_date(layout):
    p = params(*layout)
    run(p)
    result = run(p, check_mode=True)
    assert (result.result["changed"], result.result["needs_update"]) == (False, False)


@pytest.mark.parametrize("missing", [{"getcap"}, {"getcap", "setcap"}])
def test_missing_libcap_tools_fail_with_the_install_hint(tmp_path, missing):
    """Documented: fail_json "if getcap is missing" with an install hint. The code waited
    for rc 127, which the real run_command never returns; the user got a bare
    "[Errno 2] No such file or directory" instead of "install libcap2-bin"."""
    target = tmp_path / "tool"
    target.write_text("x")
    module = DeployModule({}, missing_bins=missing)
    with pytest.raises(Exit) as exc:
        vd._Caps(module).ensure(str(target), "cap_net_raw+ep")
    assert "getcap is required" in exc.value.result["msg"]
    assert "libcap" in exc.value.result["hint"]


def test_missing_setcap_fails_with_the_install_hint(tmp_path):
    target = tmp_path / "tool"
    target.write_text("x")
    module = DeployModule({}, missing_bins={"setcap"})
    with pytest.raises(Exit) as exc:
        vd._Caps(module).ensure(str(target), "cap_net_raw+ep")
    assert "setcap is required" in exc.value.result["msg"]
