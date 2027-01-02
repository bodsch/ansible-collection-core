# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""Small module_utils shared by the bodsch collections:

- lists.py: compare_two_lists, find_in_list
- file.py: create_link, remove_file, chmod
- cache/cache_valid.py: cache_valid
- module_results.py: results (46 importers), finish
- validate.py: validate
"""

from __future__ import annotations

import os
import time

import pytest

from ansible_collections.bodsch.core.plugins.module_utils.cache.cache_valid import cache_valid
from ansible_collections.bodsch.core.plugins.module_utils.file import chmod, create_link, remove_file
from ansible_collections.bodsch.core.plugins.module_utils.lists import compare_two_lists, find_in_list
from ansible_collections.bodsch.core.plugins.module_utils.module_results import results
from ansible_collections.bodsch.core.plugins.module_utils.validate import validate

from ansible_collections.bodsch.core.tests.unit.helpers import FakeModule


# --- lists ---------------------------------------------------------------------------


def test_compare_two_lists_reports_items_only_in_the_second_list():
    assert compare_two_lists(["a", "b"], ["b", "c", "d"]) == (True, ["c", "d"], [])
    assert compare_two_lists(["a", "b"], ["b"]) == (False, [], [])


def test_compare_two_lists_debug_message_only_when_there_are_differences():
    """The debug message used to appear only when there was *no* difference."""
    changed, diff, msg = compare_two_lists(["a"], ["a", "b"], debug=True)
    assert changed is True
    assert msg == ["There are 1 differences:", "  ['b']"]

    assert compare_two_lists(["a"], ["a"], debug=True) == (False, [], [])


def test_find_in_list():
    data = [{"x": 1}, {"y": 2}, {"y": 3}]
    assert find_in_list(data, "y") == {"y": 2}
    assert find_in_list(data, "z") is None


# --- file ----------------------------------------------------------------------------


def test_create_link(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.write_text("x")
    create_link(str(src), str(dst))
    assert os.readlink(dst) == str(src)


def test_create_link_force_replaces_an_existing_link(tmp_path):
    old, new, dst = tmp_path / "old", tmp_path / "new", tmp_path / "dst"
    os.symlink(old, dst)
    create_link(str(new), str(dst), force=True)
    assert os.readlink(dst) == str(new)


def test_create_link_force_without_destination(tmp_path):
    """force=True used to fail with FileNotFoundError when there was nothing to replace."""
    src, dst = tmp_path / "src", tmp_path / "dst"
    create_link(str(src), str(dst), force=True)
    assert os.readlink(dst) == str(src)


def test_remove_file_and_chmod(tmp_path):
    f = tmp_path / "f"
    f.write_text("x")
    chmod(str(f), "0600")
    assert (f.stat().st_mode & 0o777) == 0o600
    chmod(str(f), None)
    assert (f.stat().st_mode & 0o777) == 0o600
    assert remove_file(str(f)) is True
    assert remove_file(str(f)) is False
    chmod(str(f), "0644")  # missing file: no error


# --- cache_valid ---------------------------------------------------------------------


def test_cache_valid_missing_file_is_expired(tmp_path):
    assert cache_valid(FakeModule({}), str(tmp_path / "nope")) is True


def test_cache_valid_fresh_file(tmp_path):
    f = tmp_path / "cache"
    f.write_text("x")
    assert cache_valid(FakeModule({}), str(f), cache_minutes=5) is False
    assert f.exists()


@pytest.mark.parametrize("remove, exists_after", [(True, False), (False, True)])
def test_cache_valid_expired_file(tmp_path, remove, exists_after):
    f = tmp_path / "cache"
    f.write_text("x")
    old = time.time() - 3600
    os.utime(f, (old, old))
    assert cache_valid(FakeModule({}), str(f), cache_minutes=30, cache_file_remove=remove) is True
    assert f.exists() is exists_after


# --- module_results ------------------------------------------------------------------


def test_results():
    state = [
        {"a": {"state": "written", "changed": True}},
        {"b": {"state": "unchanged"}},
        {"c": {"failed": True, "msg": "boom"}},
    ]
    has_state, has_changed, has_failed, s, c, f = results(FakeModule({}), state)
    assert (has_state, has_changed, has_failed) == (True, True, True)
    assert set(s) == {"a", "b"}
    assert set(c) == {"a"}
    assert set(f) == {"c"}
    assert results(FakeModule({}), []) == (False, False, False, {}, {}, {})


# --- validate ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value, expected",
    [("x", "x"), ([1], [1]), ({"a": 1}, {"a": 1}), (5, 5), ("", "d"), ([], "d"), (None, "d"), (0, "d")],
)
def test_validate(value, expected):
    assert validate(value, "d") == expected


# --- module_results.finish ---------------------------------------------------------------


class _ExitModule:
    def __init__(self):
        self.exited = self.failed = None

    def exit_json(self, **kwargs):
        self.exited = kwargs

    def fail_json(self, msg, **kwargs):
        self.failed = dict(kwargs, msg=msg)


@pytest.mark.parametrize("result, msg", [
    ({"failed": True, "msg": "boom", "rc": 2}, "boom"),
    ({"failed": True, "message": "can not find key"}, "can not find key"),  # openvpn/openvpn_ovpn use "message"
    ({"failed": True}, "The module failed without a message."),
])
def test_finish_fails_with_a_message(result, msg):
    """exit_json(failed=True) without msg showed only "Module failed: Unknown error."."""
    from ansible_collections.bodsch.core.plugins.module_utils.module_results import finish
    module = _ExitModule()
    finish(module, dict(result))
    assert module.exited is None
    assert module.failed["msg"] == msg and "failed" not in module.failed


def test_finish_exits_on_success():
    from ansible_collections.bodsch.core.plugins.module_utils.module_results import finish
    module = _ExitModule()
    finish(module, {"failed": False, "changed": True, "msg": "ok"})
    assert module.failed is None and module.exited == {"failed": False, "changed": True, "msg": "ok"}
