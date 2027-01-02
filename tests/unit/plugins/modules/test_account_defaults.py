# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.account_defaults, run end to end against the local account database."""

from __future__ import annotations

import grp
import importlib
import os
import pwd

import pytest

from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main

MODULE = "ansible_collections.bodsch.core.plugins.modules.account_defaults"
MISSING = "no-such-user-bodsch-core"

ME = pwd.getpwuid(os.getuid())
MY_GROUP = grp.getgrgid(ME.pw_gid).gr_name


def run(**args):
    return run_module_main(importlib.import_module(MODULE), args)


def test_explicit_user_with_primary_group():
    result = run(user=ME.pw_name, default_user="root")
    assert not result.failed
    assert {k: result.result[k] for k in ("user", "group", "uid", "gid", "source_user", "source_group", "user_exists", "changed")} == {
        "user": ME.pw_name, "group": MY_GROUP, "uid": ME.pw_uid, "gid": ME.pw_gid,
        "source_user": "explicit", "source_group": "primary", "user_exists": True, "changed": False,
    }


def test_blank_user_falls_back_to_default_user():
    result = run(user="  ", default_user=f" {ME.pw_name} ")
    assert (result.result["user"], result.result["source_user"]) == (ME.pw_name, "default")


def test_explicit_group_wins():
    result = run(user=ME.pw_name, group="web")
    assert (result.result["group"], result.result["source_group"]) == ("web", "explicit")
    assert result.result["gid"] == ME.pw_gid  # still the user's primary gid, as documented


def test_no_user_at_all_fails():
    result = run(group="web")
    assert result.failed and "Either 'user' or 'default_user'" in result.result["msg"]


def test_missing_user_fails_by_default():
    result = run(user=MISSING)
    assert result.failed and MISSING in result.result["msg"]


@pytest.mark.parametrize("group, source", [(None, "unresolved"), ("web", "explicit")])
def test_missing_user_tolerated(group, source):
    result = run(user=MISSING, group=group, fail_on_missing_user=False)
    assert not result.failed
    assert result.result["user_exists"] is False
    assert (result.result["uid"], result.result["gid"]) == (None, None)  # returned, as null
    assert (result.result["group"], result.result["source_group"]) == (group or "", source)


def test_check_mode_gives_the_same_result():
    result = run(user=ME.pw_name, _ansible_check_mode=True)
    assert not result.failed and result.result["group"] == MY_GROUP and result.result["changed"] is False
