# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.facts with real files; facts.d and the cache are redirected to a temp dir.

The generated .fact file is executed with a real bash, the way Ansible's setup module
runs executable local facts.
"""

from __future__ import annotations

import json
import os
import subprocess

import pytest

from ansible_collections.bodsch.core.plugins.modules.facts import AnsibleFacts

from ansible_collections.bodsch.core.tests.unit.helpers import FakeModule


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(AnsibleFacts, "CACHE_ROOT", str(tmp_path / "cache"))
    monkeypatch.setattr(AnsibleFacts, "FACTS_DIRECTORY", str(tmp_path / "facts.d"))
    return tmp_path


def run(facts=None, check_mode=False, **params):
    values = {"state": "present", "name": "app", "facts": facts or {}, "append": True}
    values.update(params)
    return AnsibleFacts(FakeModule(values, check_mode=check_mode)).run()


def gathered(dirs, name="app"):
    """What Ansible's setup module gets: the stdout of the executable .fact file, as JSON.

    stdin is closed and the run has a deadline: a fact file that expands $(...) again
    could block on input and hang the suite instead of failing this test.
    """
    out = subprocess.run([str(dirs / "facts.d" / f"{name}.fact")], capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL, timeout=10).stdout
    return json.loads(out)


def test_write_then_unchanged(dirs):
    first = run({"version": "2.10", "user": "icinga2"})
    second = run({"version": "2.10", "user": "icinga2"})

    assert first["changed"] is True and second["changed"] is False
    assert gathered(dirs) == {"version": "2.10", "user": "icinga2"}
    assert os.access(dirs / "facts.d" / "app.fact", os.X_OK)


def test_shell_syntax_in_values_is_not_expanded(dirs):
    """The unquoted heredoc expanded $VAR, `cmd` and $(cmd) when the facts were gathered."""
    marker = dirs / "pwned"
    facts = {"salt": "a$1b$HOME", "cmd": f"$(touch {marker})", "tick": "`id`", "slash": "back\\slash"}

    run(facts)

    assert gathered(dirs) == facts
    assert not marker.exists()


def test_old_fact_file_is_rewritten(dirs):
    """A .fact file written by an older version (or edited by hand) is replaced although the cache matches."""
    run({"salt": "a$1b"})
    fact = dirs / "facts.d" / "app.fact"
    fact.write_text(fact.read_text().replace("cat <<'EOF'", "cat <<EOF"))

    result = run({"salt": "a$1b"})

    assert result["changed"] is True
    assert gathered(dirs) == {"salt": "a$1b"}


def test_append_and_replace(dirs):
    run({"a": 1})
    run({"b": 2})
    assert gathered(dirs) == {"a": 1, "b": 2}
    run({"c": 3}, append=False)
    assert gathered(dirs) == {"c": 3}


def test_check_mode_writes_nothing(dirs):
    result = run({"a": 1}, check_mode=True)
    assert result["changed"] is True
    assert not (dirs / "facts.d").exists() and not (dirs / "cache").exists()


def test_absent(dirs):
    run({"a": 1})
    assert run(state="absent", check_mode=True)["changed"] is True
    assert (dirs / "facts.d" / "app.fact").exists()
    assert run(state="absent")["changed"] is True
    assert run(state="absent")["changed"] is False
    assert not (dirs / "facts.d" / "app.fact").exists()


@pytest.mark.parametrize("name", ["../etc/evil", "a/b", "", "."])
def test_invalid_name_fails(dirs, name):
    """The name became part of two paths: '../' wrote outside facts.d and the cache."""
    with pytest.raises(SystemExit):
        run({"a": 1}, name=name)
    assert not (dirs / "etc").exists()


def test_fact_file_and_directory_are_not_group_writable(dirs):
    """The executable .fact file (run as root by the setup module) and facts.d got 0775."""
    run({"version": "1"})
    assert os.stat(dirs / "facts.d" / "app.fact").st_mode & 0o777 == 0o755
    assert os.stat(dirs / "facts.d").st_mode & 0o777 == 0o755


def test_failed_write_keeps_the_old_fact_file(dirs, monkeypatch):
    """The .fact file was rewritten in place first; when the cache write failed afterwards
    the host had new facts with a stale cache. Now the .fact file is replaced last."""
    run({"version": "1"})
    from ansible_collections.bodsch.core.plugins.modules import facts as facts_module

    def broken_dump(*args, **kwargs):
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as patch:
        patch.setattr(facts_module.json, "dump", broken_dump)
        with pytest.raises(OSError):
            run({"version": "2"})
    assert gathered(dirs) == {"version": "1"}
    assert not [p for p in os.listdir(dirs / "facts.d") if p != "app.fact"]

    assert run({"version": "2"})["changed"] is True
    assert gathered(dirs) == {"version": "2"}


def _main(dirs, args):
    import importlib
    from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main
    module = importlib.import_module("ansible_collections.bodsch.core.plugins.modules.facts")
    return run_module_main(module, args)


def test_absent_needs_no_facts(dirs):
    """facts was required even for state=absent."""
    run({"version": "1"})
    result = _main(dirs, {"name": "app", "state": "absent"})
    assert not result.failed, result.result
    assert result.result["changed"] is True and not (dirs / "facts.d" / "app.fact").exists()


def test_present_still_requires_facts(dirs):
    result = _main(dirs, {"name": "app"})
    assert result.failed and "facts" in result.result["msg"]
