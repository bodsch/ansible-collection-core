# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.syslog_cmd through main(); the syslog-ng binary is faked.

Output format of `syslog-ng --version` (Debian 12 / syslog-ng 3.38 and 4.x):
    syslog-ng 3 (3.38.1)
    Config version: 3.35
    Installer-Version: 3.38.1
"""

from __future__ import annotations

import importlib

import pytest

from ansible.module_utils import basic

from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main

MODULE = "ansible_collections.bodsch.core.plugins.modules.syslog_cmd"

VERSION_38 = "syslog-ng 3 (3.38.1)\nConfig version: 3.35\nInstaller-Version: 3.38.1\nRevision: 3.38.1-2\n"
VERSION_48 = "syslog-ng 4 (4.8.1)\nConfig version: 4.2\nInstaller-Version: 4.8.1\n"
SYNTAX_ERROR = ("Error parsing config, syntax error, unexpected LL_IDENTIFIER in /etc/syslog-ng/syslog-ng.conf:12:1-12:4:\n"
                "12-----> foo\n")


@pytest.fixture
def syslog_ng(monkeypatch):
    state = {"rc": 0, "out": VERSION_38, "err": "", "calls": [], "installed": True}

    def get_bin_path(self, name, *args, **kwargs):
        return f"/usr/sbin/{name}" if state["installed"] else None

    def run_command(self, cmd, *args, **kwargs):
        state["calls"].append(cmd)
        return state["rc"], state["out"], state["err"]

    monkeypatch.setattr(basic.AnsibleModule, "get_bin_path", get_bin_path)
    monkeypatch.setattr(basic.AnsibleModule, "run_command", run_command)
    return state


def run(*parameters, **extra):
    return run_module_main(importlib.import_module(MODULE), {"parameters": list(parameters), **extra}).result


@pytest.mark.parametrize("out, version", [(VERSION_38, "3.38"), (VERSION_48, "4.8")])
def test_version(syslog_ng, out, version):
    syslog_ng["out"] = out
    result = run("--version")
    assert result["failed"] is False and result["version"] == version


def test_syntax_ok(syslog_ng):
    syslog_ng["out"] = ""
    result = run("--syntax-only")
    assert result["failed"] is False and result["msg"] == "syntax okay"
    assert syslog_ng["calls"] == [["/usr/sbin/syslog-ng", "--syntax-only"]]


def test_syntax_error_says_why(syslog_ng):
    """failed=true without msg: Ansible only showed "Unknown error"."""
    syslog_ng.update(rc=1, out="", err=SYNTAX_ERROR)
    result = run("--syntax-only")
    assert result["failed"] is True and "syntax error" in result["msg"]


@pytest.mark.parametrize("parameter", ["--syntax-only", "--version"])
def test_read_only_commands_run_in_check_mode(syslog_ng, parameter):
    """The role's handler validates with check_mode: true: that always answered "syntax okay"
    without running syslog-ng, so a broken config was never detected."""
    syslog_ng.update(rc=1, out="", err=SYNTAX_ERROR) if parameter == "--syntax-only" else None
    result = run(parameter, _ansible_check_mode=True)
    assert syslog_ng["calls"], "syslog-ng was not executed"
    if parameter == "--syntax-only":
        assert result["failed"] is True
    else:
        assert result["version"] == "3.38"


def test_other_parameters_are_rejected_with_a_message(syslog_ng):
    result = run("--foreground")
    assert result["failed"] is True and "--version" in result["msg"]
    assert syslog_ng["calls"] == []


def test_split_parameters(syslog_ng):
    syslog_ng["out"] = ""
    run("--syntax-only", "--cfgfile /tmp/x.conf")
    assert syslog_ng["calls"] == [["/usr/sbin/syslog-ng", "--syntax-only", "--cfgfile", "/tmp/x.conf"]]


def test_not_installed(syslog_ng):
    syslog_ng["installed"] = False
    result = run("--version")
    assert result["failed"] is True and "syslog-ng" in result["msg"]
