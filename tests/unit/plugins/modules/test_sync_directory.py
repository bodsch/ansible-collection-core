# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.sync_directory"""

from __future__ import annotations

import importlib

import pytest

from ansible_collections.bodsch.core.tests.unit.helpers import (
    blocked_imports,
    run_module_main,
)

MODULE = "ansible_collections.bodsch.core.plugins.modules.sync_directory"


@pytest.mark.parametrize("check_mode", [False, True])
def test_missing_dirsync_fails_with_install_hint(tmp_path, check_mode):
    """Without dirsync on the target the module must say so, not die with a traceback.

    Check mode fails too: a real run could not succeed, so predicting "ok" would lie.
    """
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    dst.mkdir()

    with blocked_imports(("dirsync",)):
        module = importlib.import_module(MODULE)
        result = run_module_main(module, {
            "source_directory": str(src),
            "destination_directory": str(dst),
            "_ansible_check_mode": check_mode,
        })

    assert result.failed
    assert "dirsync" in result.result["msg"]
    assert "Failed to import the required Python library" in result.result["msg"]
    assert result.result.get("exception"), "the original ImportError should be passed on"
    assert not any(dst.iterdir()), "nothing may be written"


# --- with the real dirsync (skipped where it is not installed) --------------------------


@pytest.fixture
def dirs(tmp_path):
    pytest.importorskip("dirsync")
    src, dst = tmp_path / "src", tmp_path / "dst"
    (src / "sub").mkdir(parents=True)
    (src / "a.conf").write_text("a")
    (src / "b.log").write_text("b")
    (src / "sub" / "c.conf").write_text("c")
    dst.mkdir()
    return src, dst


def sync(src, dst, **args):
    module = importlib.import_module(MODULE)
    return run_module_main(module, {"source_directory": str(src), "destination_directory": str(dst), **args}).result


def files(path):
    return sorted(str(p.relative_to(path)) for p in path.rglob("*") if p.is_file())


def test_sync_then_unchanged(dirs):
    src, dst = dirs
    assert sync(src, dst)["changed"] is True
    assert files(dst) == ["a.conf", "b.log", "sub/c.conf"]
    assert sync(src, dst)["changed"] is False


def test_updated_file_is_changed(dirs):
    """dirsync logs 'files were updated by content/timestamp'; that was reported as unchanged."""
    src, dst = dirs
    sync(src, dst)
    (src / "a.conf").write_text("new content")
    result = sync(src, dst)
    assert result["changed"] is True and (dst / "a.conf").read_text() == "new content"


def test_purge_is_changed(dirs):
    """Purged files were reported as unchanged."""
    src, dst = dirs
    sync(src, dst)
    (src / "b.log").unlink()
    result = sync(src, dst, arguments={"purge": True})
    assert result["changed"] is True and files(dst) == ["a.conf", "sub/c.conf"]


def test_exclude_pattern(dirs):
    """dirsync expects lists of regexes; the combined string was split into single characters."""
    src, dst = dirs
    sync(src, dst, exclude_pattern=[r"\.log$"])
    assert files(dst) == ["a.conf", "sub/c.conf"]


def test_include_pattern_overrides_exclude(dirs):
    src, dst = dirs
    sync(src, dst, exclude_pattern=[r".*\.log$", r".*\.conf$"], include_pattern=[r"^a\.conf$"])
    assert files(dst) == ["a.conf"]


def test_create_missing_destination(dirs):
    """arguments.create was documented but the missing destination was rejected before."""
    src, dst = dirs
    target = dst / "new"
    result = sync(src, target, arguments={"create": True})
    assert result["changed"] is True and files(target) == ["a.conf", "b.log", "sub/c.conf"]


def test_missing_destination_without_create(dirs):
    src, dst = dirs
    result = sync(src, dst / "new")
    assert result["failed"] is True and "destination" in result["msg"]


def test_destination_modes_are_kept(dirs):
    """force=True made dirsync chmod every target directory to 1911 (= 0o3567, world-writable)
    and its parent too; updated files got 1638 (= 0o3146)."""
    src, dst = dirs
    dst.chmod(0o750)
    sync(src, dst)
    (dst / "a.conf").chmod(0o640)
    (src / "a.conf").write_text("new content")
    sync(src, dst)
    assert dst.stat().st_mode & 0o7777 == 0o750
    assert dst.parent.stat().st_mode & 0o7777 != 0o3567
    assert (dst / "sub").stat().st_mode & 0o7777 & 0o7002 == 0
    assert (dst / "a.conf").stat().st_mode & 0o7777 & 0o7002 == 0


def test_copy_errors_fail(dirs, monkeypatch):
    """dirsync logs a failed copy and goes on; that was reported as success."""
    import dirsync.syncer
    real_copy2 = dirsync.syncer.shutil.copy2

    def copy2(src, dst, *args, **kwargs):
        if src.endswith("b.log"):
            raise OSError(28, "No space left on device")
        return real_copy2(src, dst, *args, **kwargs)

    src, dst = dirs
    monkeypatch.setattr(dirsync.syncer.shutil, "copy2", copy2)
    result = sync(src, dst)
    assert result["failed"] is True and "errors in copying 1 files" in result["msg"]


def test_check_mode_predicts_change(dirs):
    """Check mode always said unchanged."""
    src, dst = dirs
    result = sync(src, dst, _ansible_check_mode=True)
    assert result["changed"] is True and files(dst) == []
    sync(src, dst)
    assert sync(src, dst, _ansible_check_mode=True)["changed"] is False


def test_check_mode_sees_updates_purges_and_filters(dirs):
    import os
    src, dst = dirs
    sync(src, dst, exclude_pattern=[r"\.log$"])
    # excluded file only: still unchanged
    assert sync(src, dst, exclude_pattern=[r"\.log$"], _ansible_check_mode=True)["changed"] is False

    (src / "a.conf").write_text("new")
    st = os.stat(dst / "a.conf")
    os.utime(src / "a.conf", (st.st_atime + 10, st.st_mtime + 10))
    assert sync(src, dst, exclude_pattern=[r"\.log$"], _ansible_check_mode=True)["changed"] is True
    sync(src, dst, exclude_pattern=[r"\.log$"])

    (dst / "stale").write_text("x")
    assert sync(src, dst, exclude_pattern=[r"\.log$"], _ansible_check_mode=True)["changed"] is False
    result = sync(src, dst, exclude_pattern=[r"\.log$"], arguments={"purge": True}, _ansible_check_mode=True)
    assert result["changed"] is True and (dst / "stale").exists()


def test_check_mode_missing_destination(dirs):
    src, dst = dirs
    assert sync(src, dst / "new", arguments={"create": True}, _ansible_check_mode=True)["changed"] is True
    assert not (dst / "new").exists()
    assert sync(src, dst / "new", _ansible_check_mode=True)["failed"] is True
