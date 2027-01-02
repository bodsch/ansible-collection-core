# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core module_utils/atomic_file: AtomicFileWriter

Used by pip_requirements here and by bodsch.systemd (unit_files, networkd_profiles).
Failures are provoked through the real filesystem where possible; only fsync is
replaced, to simulate a full disk.
"""

from __future__ import annotations

import os

import pytest

from ansible_collections.bodsch.core.plugins.module_utils.atomic_file import AtomicFileWriter


def _files(directory):
    return sorted(os.listdir(directory))


# --- writing ---------------------------------------------------------------------------

def test_creates_new_file(tmp_path):
    target = tmp_path / "out.txt"
    with AtomicFileWriter(target) as fh:
        fh.write("hello\n")
    assert target.read_text() == "hello\n"
    assert _files(tmp_path) == ["out.txt"]


def test_replaces_existing_file(tmp_path):
    target = tmp_path / "out.txt"
    target.write_text("old\n")
    with AtomicFileWriter(str(target)) as fh:
        fh.write("new\n")
    assert target.read_text() == "new\n"


def test_text_mode_uses_utf8_by_default(tmp_path):
    target = tmp_path / "out.txt"
    with AtomicFileWriter(target) as fh:
        fh.write("Grüße ✓\n")
    assert target.read_bytes() == "Grüße ✓\n".encode("utf-8")


def test_binary_mode(tmp_path):
    target = tmp_path / "out.bin"
    with AtomicFileWriter(target, mode="wb", encoding=None) as fh:
        fh.write(b"\x00\xff")
    assert target.read_bytes() == b"\x00\xff"


def test_binary_mode_with_encoding_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="encoding"):
        AtomicFileWriter(tmp_path / "out.bin", mode="wb")


def test_stages_in_the_destination_directory(tmp_path):
    """Same filesystem, otherwise os.replace() is not atomic (or fails across devices)."""
    target = tmp_path / "out.txt"
    with AtomicFileWriter(target, suffix=".staging") as fh:
        assert os.path.dirname(fh.name) == str(tmp_path)
        assert fh.name.endswith(".staging")
        assert not target.exists(), "destination must not appear before the block ends"


def test_creates_missing_parent_directories(tmp_path):
    target = tmp_path / "a" / "b" / "out.txt"
    with AtomicFileWriter(target) as fh:
        fh.write("x")
    assert target.read_text() == "x"


def test_mode_set_by_caller_inside_the_block_is_kept(tmp_path):
    """bodsch.systemd and pip_requirements rely on this: fchmod on the staged file."""
    target = tmp_path / "out.txt"
    with AtomicFileWriter(target) as fh:
        fh.write("x")
        os.fchmod(fh.fileno(), 0o640)
    assert os.stat(target).st_mode & 0o777 == 0o640


def test_symlink_destination_is_replaced_not_followed(tmp_path):
    """os.replace() semantics: the link becomes a regular file, its old target stays as it was."""
    real = tmp_path / "real.txt"
    real.write_text("real\n")
    link = tmp_path / "link.txt"
    link.symlink_to(real)

    with AtomicFileWriter(link) as fh:
        fh.write("new\n")

    assert not link.is_symlink() and link.read_text() == "new\n"
    assert real.read_text() == "real\n"


# --- failures --------------------------------------------------------------------------

def test_exception_in_block_keeps_old_file_and_removes_temp(tmp_path):
    target = tmp_path / "out.txt"
    target.write_text("old\n")

    with pytest.raises(RuntimeError, match="boom"):
        with AtomicFileWriter(target) as fh:
            fh.write("half")
            raise RuntimeError("boom")

    assert target.read_text() == "old\n"
    assert _files(tmp_path) == ["out.txt"]


def test_fsync_failure_keeps_old_file_and_removes_temp(tmp_path, monkeypatch):
    """E.g. disk full while flushing: the error surfaces, the old file stays complete."""
    target = tmp_path / "out.txt"
    target.write_text("old\n")

    def fsync(fd):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "fsync", fsync)
    with pytest.raises(OSError, match="No space left"):
        with AtomicFileWriter(target) as fh:
            fh.write("new\n")
    monkeypatch.undo()

    assert target.read_text() == "old\n"
    assert _files(tmp_path) == ["out.txt"]


def test_failed_replace_removes_temp(tmp_path):
    """If the final os.replace() fails (here: destination is a directory), no staging file may remain."""
    target = tmp_path / "out.txt"
    target.mkdir()

    with pytest.raises(OSError):
        with AtomicFileWriter(target) as fh:
            fh.write("new\n")

    assert _files(tmp_path) == ["out.txt"]
    assert target.is_dir()


def test_writer_can_be_reused(tmp_path):
    target = tmp_path / "out.txt"
    writer = AtomicFileWriter(target)
    with writer as fh:
        fh.write("one\n")
    with writer as fh:
        fh.write("two\n")
    assert target.read_text() == "two\n"
    assert _files(tmp_path) == ["out.txt"]


# --- file mode -------------------------------------------------------------------------

@pytest.fixture
def umask():
    """Set a umask for the test and restore the previous one afterwards."""
    saved = os.umask(0o022)
    os.umask(saved)

    def apply(value):
        os.umask(value)

    yield apply
    os.umask(saved)


@pytest.mark.parametrize("mask, expected", [(0o022, 0o644), (0o027, 0o640), (0o077, 0o600)])
def test_new_file_gets_mode_like_open(tmp_path, umask, mask, expected):
    """Without fchmod a new file gets 0666 minus umask, as open() would create it, not 0600."""
    umask(mask)
    target = tmp_path / "out.txt"
    with AtomicFileWriter(target) as fh:
        fh.write("x")
    assert os.stat(target).st_mode & 0o7777 == expected


@pytest.mark.parametrize("existing", [0o644, 0o640, 0o755, 0o600])
def test_existing_file_keeps_its_mode(tmp_path, umask, existing):
    umask(0o077)  # must not matter for existing files
    target = tmp_path / "out.txt"
    target.write_text("old\n")
    os.chmod(target, existing)

    with AtomicFileWriter(target) as fh:
        fh.write("new\n")

    assert os.stat(target).st_mode & 0o7777 == existing


def test_caller_fchmod_wins_over_existing_mode(tmp_path):
    target = tmp_path / "out.txt"
    target.write_text("old\n")
    os.chmod(target, 0o644)

    with AtomicFileWriter(target) as fh:
        fh.write("new\n")
        os.fchmod(fh.fileno(), 0o600)

    assert os.stat(target).st_mode & 0o7777 == 0o600


def test_umask_is_left_unchanged(tmp_path, umask):
    umask(0o027)
    with AtomicFileWriter(tmp_path / "out.txt") as fh:
        fh.write("x")
    current = os.umask(0o027)
    assert current == 0o027
