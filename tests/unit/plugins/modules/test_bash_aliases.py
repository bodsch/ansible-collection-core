# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.bash_aliases with real files in a temp home directory.

Only the account lookup is faked: pwd.getpwnam returns the current uid/gid with a
temp home, so chown works without root.
"""

from __future__ import annotations

import os
import pwd
import stat
import subprocess

import pytest

from ansible_collections.bodsch.core.plugins.modules import bash_aliases
from ansible_collections.bodsch.core.plugins.modules.bash_aliases import BashAliasManager

from ansible_collections.bodsch.core.tests.unit.helpers import FakeModule

BEGIN = "# BEGIN ANSIBLE MANAGED BASH ALIASES"


class AliasModule(FakeModule):
    def __init__(self, params, check_mode=False):
        defaults = {"state": "present", "backup": False, "fail_on_error": True, "common_aliases": [], "common_functions": []}
        super().__init__(dict(defaults, **params), check_mode=check_mode)
        self.backups = []

    def backup_local(self, path):
        dest = f"{path}.bak"
        with open(path, "rb") as src, open(dest, "wb") as dst:
            dst.write(src.read())
        self.backups.append(dest)
        return dest


@pytest.fixture
def home(tmp_path, monkeypatch):
    real = pwd.getpwuid(os.getuid())
    home = tmp_path / "alice"
    home.mkdir()
    users = {"alice": pwd.struct_passwd(("alice", "x", real.pw_uid, real.pw_gid, "", str(home), "/bin/bash"))}

    def getpwnam(name):
        return users[name]

    monkeypatch.setattr(bash_aliases.pwd, "getpwnam", getpwnam)
    return home


def user(**kwargs):
    entry = {"name": "alice", "aliases": [], "functions": [], "manage_bashrc": True,
             "aliases_filename": ".bash_aliases", "functions_filename": ".bash_functions", "bashrc_filename": ".bashrc"}
    entry.update(kwargs)
    return entry


def run(users, check_mode=False, **params):
    module = AliasModule(dict(users=users, **params), check_mode=check_mode)
    return module, BashAliasManager(module).run()


def mode_of(path):
    return stat.S_IMODE(os.stat(path).st_mode)


# --- present --------------------------------------------------------------------------


def test_present_then_unchanged(home):
    users = [user(aliases=[{"alias": "foo", "command": "echo 'foo'", "comment": "say foo"}],
                  functions=[{"name": "mkcd", "content": 'mkdir -p "$1" && cd "$1"\n'}])]
    _m, first = run(users, common_aliases=[{"alias": "ll", "command": "ls -lah"}])
    _m, second = run(users, common_aliases=[{"alias": "ll", "command": "ls -lah"}])

    assert first["changed"] is True and second["changed"] is False
    assert (home / ".bash_aliases").read_text() == (
        "# Managed by Ansible module bash_aliases. Do not edit manually.\n\n"
        "alias ll='ls -lah'\n# say foo\nalias foo='echo '\"'\"'foo'\"'\"''\n"
    )
    assert "mkcd() {\n  mkdir -p \"$1\" && cd \"$1\"\n}\n" in (home / ".bash_functions").read_text()
    assert (home / ".bashrc").read_text().startswith(BEGIN)
    assert mode_of(home / ".bash_aliases") == 0o644


def test_rendered_files_work_in_bash(home):
    run([user(aliases=[{"alias": "foo", "command": "echo 'it''s'"}],
              functions=[{"name": "greet", "content": 'echo "hi $1"'}])])
    out = subprocess.run(
        ["bash", "-c", f'shopt -s expand_aliases; . "{home}/.bashrc"\nfoo; greet bob'],
        capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL, timeout=10,
    ).stdout
    assert out == "its\nhi bob\n"


def test_block_appended_to_existing_bashrc_keeps_mode(home):
    """The existing .bashrc used to be rewritten with mode 0644, whatever it had."""
    bashrc = home / ".bashrc"
    bashrc.write_text("export EDITOR=vi\n")
    os.chmod(bashrc, 0o600)

    run([user()])

    text = bashrc.read_text()
    assert text.startswith("export EDITOR=vi\n\n" + BEGIN)
    assert mode_of(bashrc) == 0o600


def test_multiline_comment_stays_a_comment(home):
    """Only the first comment line got a '#': the rest of the comment ended up as bash code."""
    run([user(aliases=[{"alias": "foo", "command": "true", "comment": "first\ntouch /tmp/pwned"}])])
    text = (home / ".bash_aliases").read_text()
    assert "# first\n# touch /tmp/pwned\nalias foo='true'\n" in text


def test_check_mode_writes_nothing(home):
    _m, result = run([user(aliases=[{"alias": "foo", "command": "true"}])], check_mode=True)
    assert result["changed"] is True
    assert os.listdir(home) == []


def test_backup_on_change(home):
    (home / ".bash_aliases").write_text("alias old='true'\n")
    module, _result = run([user()], backup=True)
    assert module.backups == [str(home / ".bash_aliases") + ".bak"]


# --- absent ---------------------------------------------------------------------------


def test_absent_removes_files_and_block(home):
    bashrc = home / ".bashrc"
    bashrc.write_text("export EDITOR=vi\n")
    run([user(aliases=[{"alias": "foo", "command": "true"}])])

    _m, first = run([user()], state="absent")
    _m, second = run([user()], state="absent")

    assert first.get("failed") is None, first
    assert first["changed"] is True and second["changed"] is False
    assert sorted(os.listdir(home)) == [".bashrc"]
    assert bashrc.read_text() == "export EDITOR=vi\n"


def test_absent_check_mode_keeps_block(home):
    run([user()])
    _m, result = run([user()], state="absent", check_mode=True)
    assert result.get("failed") is None, result
    assert result["changed"] is True
    assert BEGIN in (home / ".bashrc").read_text()


# --- errors ---------------------------------------------------------------------------


def test_unknown_user_does_not_stop_the_others(home):
    _m, result = run([{"name": "nobody-here"}, user()])
    assert result["failed"] is True and result["changed"] is True
    assert [(r["user"], r["status"]) for r in result["results"]] == [("nobody-here", "failed"), ("alice", "ok")]
    assert "User does not exist" in result["results"][0]["error"]


def test_fail_on_error_false(home):
    _m, result = run([{"name": "nobody-here"}], fail_on_error=False)
    assert "failed" not in result and result["results"][0]["status"] == "failed"


@pytest.mark.parametrize("entry, error", [
    (user(aliases=[{"alias": "a b", "command": "x"}]), "invalid alias name"),
    (user(functions=[{"name": "f", "content": "  "}]), "must not be empty"),
    (user(aliases_filename="../x"), "basename"),
])
def test_invalid_input_is_reported(home, entry, error):
    _m, result = run([entry])
    assert result["failed"] is True and error in result["results"][0]["error"]


def test_heredoc_in_a_function_works(home):
    """Function bodies were indented by two spaces: a heredoc terminator ("EOF") then
    no longer stood at the start of the line and bash read the rest of the file into it."""
    body = "cat <<EOF\nhello\nEOF\necho done"
    run([user(functions=[{"name": "greet", "content": body}])])
    out = subprocess.run(["bash", "-c", f". {home / '.bash_functions'}; greet"],
                         capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL, timeout=10).stdout
    assert out == "hello\ndone\n"


def test_symlinked_bashrc_stays_a_symlink(home):
    """A .bashrc symlink (dotfile repository) was replaced by a regular file."""
    target = home / "dotfiles" / "bashrc"
    target.parent.mkdir()
    target.write_text("# mine\n")
    (home / ".bashrc").symlink_to(target)

    run([user(aliases=[{"alias": "ll", "command": "ls -l"}])])

    assert (home / ".bashrc").is_symlink()
    assert BEGIN in target.read_text()


def test_wrong_group_is_corrected(home, monkeypatch):
    """With unchanged content a wrong owner/group was never fixed."""
    other = [g for g in os.getgroups() if g != os.getgid()]
    if not other:
        pytest.skip("needs a second group")
    run([user(aliases=[{"alias": "ll", "command": "ls -l"}])])
    aliases = home / ".bash_aliases"
    os.chown(aliases, -1, other[0])

    _module, result = run([user(aliases=[{"alias": "ll", "command": "ls -l"}])])

    assert result["changed"] is True and os.stat(aliases).st_gid == os.getgid()
