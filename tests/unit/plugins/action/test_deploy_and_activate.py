# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.deploy_and_activate (plugins/action/deploy_and_activate.py).

The remote side (_execute_module) is faked: it records every module call and answers
like the real modules (stat, file, the deploy_and_activate_remote worker).
"""

from __future__ import annotations

import importlib
from unittest import mock

import pytest
from ansible.errors import AnsibleError
from ansible.plugins.action import ActionBase

ACTION = importlib.import_module("ansible_collections.bodsch.core.plugins.action.deploy_and_activate")
WORKER = ACTION.REMOTE_WORKER_MODULE
INSTALL_DIR = "/opt/tool/1.0"


class Remote:
    """Fake target: install_dir exists or not; the worker fails on apply when asked to."""

    def __init__(self, install_dir_exists=False, apply_fails=False):
        self.install_dir_exists = install_dir_exists
        self.apply_fails = apply_fails
        self.calls = []

    def __call__(self, module_name, module_args, task_vars=None, tmp=None, **kwargs):
        self.calls.append((module_name, dict(module_args)))
        if module_name == "ansible.builtin.stat":
            return {"stat": {"exists": self.install_dir_exists}}
        if module_name == "ansible.builtin.file":
            return {"changed": True}
        if module_args.get("check_only"):
            return {"changed": False, "needs_update": True, "activated": False, "plan": {}}
        if self.apply_fails:
            return {"failed": True, "msg": "setcap failed"}
        return {"changed": True, "activated": True, "needs_update": False, "details": {}}

    def worker_calls(self):
        return [args for name, args in self.calls if name == WORKER]

    def file_calls(self, state):
        return [args for name, args in self.calls if name == "ansible.builtin.file" and args.get("state") == state]


def run(remote, local=True, **args):
    values = {"install_dir": INSTALL_DIR, "src_dir": "/srv/build", "items": [{"name": "tool"}]}
    values.update(args)
    task = mock.MagicMock()
    task.args = values
    play_context = mock.MagicMock()
    play_context.check_mode = False
    action = ACTION.ActionModule(task, mock.MagicMock(), play_context, None, None, None)
    with mock.patch.object(ActionBase, "run", return_value={}), \
            mock.patch.object(action, "_execute_module", remote), \
            mock.patch.object(action, "_is_local_connection", return_value=local), \
            mock.patch.object(action, "_ensure_local_files_exist", return_value=None):
        return action.run(task_vars={})


@pytest.mark.parametrize("mode, expected", [(0o644, "0644"), (0o755, "0755"), ("0750", "0750"), ("640", "640")])
def test_mode_reaches_the_worker_as_octal_string(mode, expected):
    """`mode: 0644` without quotes is the int 420 in YAML; it became "420" and then 0o420 (r---w----)."""
    remote = Remote()
    run(remote, mode=mode)
    assert {args["mode"] for args in remote.worker_calls()} == {expected}


def test_worker_failure_leaves_the_cleanup_to_the_worker():
    """The action created install_dir itself, so the worker never saw it as "created by me" and kept it."""
    remote = Remote(install_dir_exists=False, apply_fails=True)
    result = run(remote)
    assert result["failed"] is True
    assert remote.file_calls("directory") == [], "install_dir must be created by the worker"
    assert all(args["cleanup_on_failure"] is True for args in remote.worker_calls())


def test_exception_keeps_an_install_dir_that_existed_before():
    """An error in the action removed install_dir even when it held an earlier deployment."""
    remote = Remote(install_dir_exists=True)
    with mock.patch.object(ACTION.ActionModule, "_stage_files_to_remote", side_effect=AnsibleError("transfer failed")):
        with pytest.raises(AnsibleError):
            run(remote, local=False)
    assert remote.file_calls("absent") == []


def test_exception_removes_an_install_dir_created_in_this_run():
    remote = Remote(install_dir_exists=False)
    with mock.patch.object(ACTION.ActionModule, "_stage_files_to_remote", side_effect=AnsibleError("transfer failed")):
        with pytest.raises(AnsibleError):
            run(remote, local=False)
    assert remote.file_calls("absent") == [{"path": INSTALL_DIR, "state": "absent"}]


def test_no_cleanup_when_disabled():
    remote = Remote(install_dir_exists=False)
    with mock.patch.object(ACTION.ActionModule, "_stage_files_to_remote", side_effect=AnsibleError("transfer failed")):
        with pytest.raises(AnsibleError):
            run(remote, local=False, cleanup_on_failure=False)
    assert remote.file_calls("absent") == []
