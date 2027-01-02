# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core module_utils/diff: SideBySide

Used by bodsch.docker (docker_common_config) and bodsch.cloud (nextcloud config) to show
a side-by-side diff of old and new configuration.
"""

from __future__ import annotations

import pytest

from ansible_collections.bodsch.core.plugins.module_utils.diff import SideBySide

SEP = " | "


class _Module:
    def log(self, *args, **kwargs):
        pass


def _diff(left, right, width=60, **kw):
    return SideBySide(_Module(), left, right).diff(width=width, as_string=False, **kw)


def _split(row):
    left, right = row.split(SEP, 1)
    return left.strip(), right.strip()


def _row_of(rows, side, text):
    for i, row in enumerate(rows):
        if text in _split(row)[side]:
            return i
    raise AssertionError(f"{text!r} not found on side {side}: {rows}")


def test_equal_and_changed_lines_are_numbered():
    rows = _diff(["a", "b", "c"], ["a", "B", "c"])
    pairs = [_split(r) for r in rows]
    assert pairs[0] == ("1: a", "1: a")
    assert ("2: b", "-") in pairs
    assert ("+", "2: B") in pairs
    assert pairs[-1] == ("3: c", "3: c")


def test_dict_input_is_compared_as_json():
    rows = _diff({"a": 1}, {"a": 2})
    assert any('"a": 1' in _split(r)[0] for r in rows)
    assert any('"a": 2' in _split(r)[1] for r in rows)


@pytest.mark.parametrize("long_side", ["left", "right", "both"])
def test_lines_after_a_wrapped_line_stay_aligned(long_side):
    """Used to break: both sides were wrapped separately, then paired by index."""
    long_left = "b " + "x " * 40 if long_side in ("left", "both") else "b short"
    long_right = "b " + "y " * 40 if long_side in ("right", "both") else "b other"
    rows = _diff(["a", long_left, "c", "d"], ["a", long_right, "c", "d"])

    assert _row_of(rows, 0, "3: c") == _row_of(rows, 1, "3: c")
    assert _row_of(rows, 0, "4: d") == _row_of(rows, 1, "4: d")
    # placeholders stay next to the line they belong to
    assert _row_of(rows, 1, "-") == _row_of(rows, 0, "2: b")
    assert _row_of(rows, 0, "+") == _row_of(rows, 1, "2: b")


def test_rows_fit_the_width():
    rows = _diff(["a " * 50], ["b " * 50], width=60)
    assert all(len(r.rstrip()) <= 60 for r in rows), rows


def test_titles():
    rows = _diff(["a"], ["a"], left_title="Original", right_title="Update")
    assert _split(rows[0]) == ("Original", "Update")
    assert set(_split(rows[1])[0]) == {"-"}


def test_invalid_input_type():
    with pytest.raises(TypeError):
        SideBySide(_Module(), 42, "a")


def test_diff_between_files(tmp_path):
    f1, f2 = tmp_path / "old", tmp_path / "new"
    f1.write_text("a\nb\n")
    f2.write_text("a\nc\n")
    out = SideBySide(_Module(), "", "").diff_between_files(f1, f2)
    assert "Original" in out and "Update" in out
    assert "2: b" in out and "2: c" in out


def test_diff_between_files_missing_file(tmp_path):
    assert SideBySide(_Module(), "", "").diff_between_files(tmp_path / "x", tmp_path / "y") == ""
