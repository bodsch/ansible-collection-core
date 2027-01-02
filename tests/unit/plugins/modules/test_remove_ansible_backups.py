# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.remove_ansible_backups through main() on real files.

Backup names follow AnsibleModule.backup_local(): <file>.<pid>.<YYYY-MM-DD@HH:MM:SS>~
"""

from __future__ import annotations

import importlib


from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main, deprecations

MODULE = "ansible_collections.bodsch.core.plugins.modules.remove_ansible_backups"


def run(**args):
    return run_module_main(importlib.import_module(MODULE), args)


def touch(directory, *names):
    for name in names:
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)


def remaining(directory):
    return sorted(str(p.relative_to(directory)) for p in directory.rglob("*") if p.is_file())


def test_keeps_the_newest_per_file(tmp_path):
    touch(tmp_path, "hosts", "hosts.100.2026-01-01@10:00:00~", "hosts.200.2026-02-01@10:00:00~",
          "hosts.300.2026-03-01@10:00:00~", "sub/x.conf.5.2026-01-01@00:00:00~")
    result = run(path=str(tmp_path), hold=1)

    assert result.result["changed"] is True
    assert remaining(tmp_path) == ["hosts", "hosts.300.2026-03-01@10:00:00~", "sub/x.conf.5.2026-01-01@00:00:00~"]
    assert sorted(result.result["removed"][str(tmp_path / "hosts")]) == [
        str(tmp_path / "hosts.100.2026-01-01@10:00:00~"), str(tmp_path / "hosts.200.2026-02-01@10:00:00~")]


def test_files_with_the_same_prefix_are_separate(tmp_path):
    """Grouped by the name up to the first dot: nginx.conf and nginx.service shared one group,
    and the only backup of nginx.service was removed."""
    touch(tmp_path, "nginx.conf.1.2026-01-01@00:00:00~", "nginx.conf.2.2026-02-01@00:00:00~",
          "nginx.service.3.2025-01-01@00:00:00~")
    run(path=str(tmp_path), hold=1)
    assert remaining(tmp_path) == ["nginx.conf.2.2026-02-01@00:00:00~", "nginx.service.3.2025-01-01@00:00:00~"]


def test_newest_by_timestamp_not_by_pid(tmp_path):
    """Sorted by path, i.e. by pid: the backup with the smaller pid string survived."""
    touch(tmp_path, "f.999.2026-01-01@00:00:00~", "f.1000.2026-06-01@00:00:00~")
    run(path=str(tmp_path), hold=1)
    assert remaining(tmp_path) == ["f.1000.2026-06-01@00:00:00~"]


def test_hold_zero_removes_all_and_check_mode_removes_nothing(tmp_path):
    touch(tmp_path, "a.1.2026-01-01@00:00:00~", "a.2.2026-01-02@00:00:00~")
    check = run(path=str(tmp_path), hold=0, _ansible_check_mode=True)
    assert check.result["changed"] is True and len(remaining(tmp_path)) == 2
    run(path=str(tmp_path), hold=0)
    assert remaining(tmp_path) == []


def test_other_files_are_ignored(tmp_path):
    touch(tmp_path, "notes~", "a.conf.bak", "a.x.2026-01-01@00:00~", "a.conf.12.2026-01-01@00:00:00")
    result = run(path=str(tmp_path), hold=0)
    assert result.result["changed"] is False and len(remaining(tmp_path)) == 4


def test_backups_without_pid_are_grouped_with_the_others(tmp_path):
    """The format of the RETURN sample (no pid) still counts."""
    touch(tmp_path, "a.conf.2026-01-01@00:00:00~", "a.conf.7.2026-02-01@00:00:00~")
    run(path=str(tmp_path), hold=1)
    assert remaining(tmp_path) == ["a.conf.7.2026-02-01@00:00:00~"]


def test_negative_hold_is_rejected(tmp_path):
    result = run(path=str(tmp_path), hold=-1)
    assert result.failed and "hold" in result.result["msg"]


def test_missing_path(tmp_path):
    result = run(path=str(tmp_path / "missing"))
    assert not result.failed and result.result["changed"] is False


def test_remove_error_is_reported(tmp_path):
    """A backup that could not be removed ended in a PermissionError traceback."""
    import os
    if os.geteuid() == 0:
        import pytest
        pytest.skip("root can remove everything")
    touch(tmp_path, "a.1.2026-01-01@00:00:00~", "a.2.2026-01-02@00:00:00~",
          "locked/b.1.2026-01-01@00:00:00~", "locked/b.2.2026-01-02@00:00:00~")
    (tmp_path / "locked").chmod(0o555)
    try:
        result = run(path=str(tmp_path), hold=1)
    finally:
        (tmp_path / "locked").chmod(0o755)

    assert result.failed and "b.1.2026-01-01@00:00:00~" in result.result["msg"]
    assert result.result["changed"] is True  # a.1 was removed
    assert not (tmp_path / "a.1.2026-01-01@00:00:00~").exists()


def test_removed_is_always_a_dict(tmp_path):
    """removed was the text "no backups found" or a dict, depending on the outcome."""
    result = run(path=str(tmp_path))
    assert result.result["removed"] == {} and result.result["msg"] == "No backups to remove."


def test_verbose_is_deprecated(tmp_path, monkeypatch):
    """verbose has no effect; passing it now warns that it will be removed."""
    recorded = deprecations(monkeypatch)
    run(path=str(tmp_path), verbose=True)
    assert any("verbose" in str(d) for d in recorded())
