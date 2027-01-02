# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.directories: path expansion through the real AnsibleModule.

``~`` and environment variables in base_path and paths[].path are expanded (used e.g.
with ``base_path: ~/.config/pipewire`` under become_user). Real directories in a temp
HOME; nothing is faked.
"""

from __future__ import annotations

import importlib

import pytest

from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main

MODULE = "ansible_collections.bodsch.core.plugins.modules.directories"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("APP_DIR", str(tmp_path / "app"))
    monkeypatch.chdir(tmp_path)  # an unexpanded "~" must not end up in the checkout
    return tmp_path


@pytest.mark.parametrize(
    "base_path, path, expected",
    [
        ("~/.config/pipewire", "client.conf.d", ".config/pipewire/client.conf.d"),
        ("$HOME/srv", "data/cache", "srv/data/cache"),
        ("${APP_DIR}", "logs", "app/logs"),
        ("/", "~/abs", "abs"),
        ("/", "$APP_DIR/abs", "app/abs"),
    ],
)
def test_tilde_and_variables_are_expanded(home, base_path, path, expected):
    module = importlib.import_module(MODULE)

    result = run_module_main(module, {"base_path": base_path, "paths": [{"path": path}], "mode": "0750"})

    assert not result.failed, result.result
    assert result.result["changed"] is True
    assert (home / expected).is_dir()
    assert result.result["directories"][0]["path"] == str(home / expected)


def test_second_run_is_unchanged(home):
    module = importlib.import_module(MODULE)
    args = {"base_path": "~/srv", "paths": [{"path": "data"}], "mode": "0750"}

    run_module_main(module, args)
    result = run_module_main(module, args)

    assert result.result["changed"] is False


# --- check mode, modes, errors -------------------------------------------------------

import grp  # noqa: E402
import os  # noqa: E402
import stat  # noqa: E402


def run(home, check_mode=False, **args):
    values = {"base_path": str(home), "paths": [{"path": "data"}], "mode": "0750"}
    values.update(args)
    if check_mode:
        values["_ansible_check_mode"] = True
    return run_module_main(importlib.import_module(MODULE), values)


def mode_of(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def test_check_mode_on_correct_directory_is_unchanged(home):
    """Check mode reported every existing directory as changed once owner/group/mode was set."""
    run(home)
    result = run(home, check_mode=True, group=grp.getgrgid(os.getgid()).gr_name)
    assert result.result["changed"] is False, result.result


def test_check_mode_predicts_mode_change_without_doing_it(home):
    run(home)
    result = run(home, check_mode=True, mode="0700")
    assert result.result["changed"] is True
    assert mode_of(home / "data") == 0o750


def test_check_mode_new_directory(home):
    result = run(home, check_mode=True)
    assert result.result["changed"] is True and result.result["directories"][0]["created"] is True
    assert not (home / "data").exists()


def test_mode_is_corrected_and_per_path_override(home):
    run(home)
    os.chmod(home / "data", 0o777)
    result = run(home, paths=[{"path": "data"}, {"path": "tmp", "mode": "700"}])
    assert result.result["changed"] is True
    assert (mode_of(home / "data"), mode_of(home / "tmp")) == (0o750, 0o700)


@pytest.mark.parametrize("args, error", [
    ({"mode": "u+rwz"}, "Invalid mode"),  # u+rwx is valid since symbolic modes are supported
    ({"owner": "no-such-user-bodsch"}, "does not exist"),
])
def test_invalid_input_fails(home, args, error):
    result = run(home, **args)
    assert result.failed and error in result.result["msg"]


def test_file_in_the_way_fails(home):
    (home / "data").write_text("x")
    result = run(home)
    assert result.failed and "not a directory" in result.result["msg"]


def test_unquoted_yaml_octal_mode(home):
    """`mode: 0750` reaches the module as int 488; read as the octal string "488" it failed,
    and 0644 (int 420) silently became mode 0420."""
    result = run(home, mode=0o644, paths=[{"path": "a"}, {"path": "b", "mode": 0o750}])
    assert not result.failed, result.result
    assert (mode_of(home / "a"), mode_of(home / "b")) == (0o644, 0o750)
    assert [d["mode"] for d in result.result["directories"]] == ["0644", "0750"]


def omode(path):
    return oct(os.stat(path).st_mode & 0o7777)


@pytest.mark.parametrize("symbolic, start, expected", [
    ("u=rwx,g=rx,o=", 0o777, 0o750),
    ("g+w", 0o755, 0o775),
    ("o-rwx", 0o755, 0o750),
    ("u=rwx,g=rx,o=rx", 0o700, 0o755),
])
def test_symbolic_mode(home, symbolic, start, expected):
    """Symbolic modes like in ansible.builtin.file failed with "invalid literal for int() with base 8"."""
    (home / "data").mkdir()
    os.chmod(home / "data", start)
    first = run(home, mode=symbolic)
    assert not first.failed, first.result
    assert first.result["changed"] is True and omode(home / "data") == oct(expected)
    assert run(home, mode=symbolic).result["changed"] is False


def test_symbolic_mode_for_a_new_directory(home):
    result = run(home, mode="u=rwx,g=rx,o=")
    assert not result.failed and omode(home / "data") == oct(0o750)
    assert result.result["directories"][0]["mode"] == "0750"


def test_symbolic_mode_check_mode(home):
    (home / "data").mkdir()
    os.chmod(home / "data", 0o755)
    assert run(home, mode="u=rwx,g=rx,o=rx", check_mode=True).result["changed"] is False
    assert run(home, mode="g+w", check_mode=True).result["changed"] is True
    assert omode(home / "data") == oct(0o755)


def test_invalid_symbolic_mode_fails(home):
    result = run(home, mode="u=rwz")
    assert result.failed and "u=rwz" in result.result["msg"]
    assert not (home / "data").exists()
