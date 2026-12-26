# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""module_utils/checksum.py: Checksum

Imported by more than 30 modules across the bodsch collections, e.g. pip_requirements
(``validate(checksum_file, requirements)``) and nginx_ssl (``validate(checksum_file=..., data=self.ssl_config)``,
where the data may be unset).
"""

from __future__ import annotations

import hashlib

import pytest

from ansible_collections.bodsch.core.plugins.module_utils.checksum import Checksum

from ansible_collections.bodsch.core.tests.unit.helpers import FakeModule


@pytest.fixture
def cs():
    return Checksum(FakeModule({}))


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_checksum_of_str_dict_and_list(cs):
    assert cs.checksum("abc") == sha256("abc")
    assert cs.checksum({"b": 1, "a": 2}) == cs.checksum({"a": 2, "b": 1}) == sha256('{"a": 2, "b": 1}')
    assert cs.checksum(["a", 1]) == sha256("a1")
    assert cs.checksum("abc", algorithm="md5") == hashlib.md5(b"abc").hexdigest()


def test_validate_round_trip(cs, tmp_path):
    checksum_file = str(tmp_path / "data.checksum")

    changed, checksum, old = cs.validate(checksum_file, {"a": 1})
    assert (changed, old) == (True, None)

    cs.write_checksum(checksum_file, checksum)
    assert cs.validate(checksum_file, {"a": 1}) == (False, checksum, checksum)
    assert cs.validate(checksum_file, {"a": 2})[0] is True


def test_validate_with_none_removes_the_checksum_file(cs, tmp_path):
    """Used to remove the file and then fail with AttributeError: 'NoneType' has no 'copy'."""
    checksum_file = tmp_path / "data.checksum"
    checksum_file.write_text("deadbeef\n")

    changed, checksum, old = cs.validate(str(checksum_file), None)

    assert not checksum_file.exists()
    assert changed is True
    assert old is None
    assert checksum == sha256("")


def test_validate_with_an_empty_checksum_file(cs, tmp_path):
    """An empty (e.g. truncated) checksum file used to raise IndexError."""
    checksum_file = tmp_path / "data.checksum"
    checksum_file.write_text("")

    changed, checksum, old = cs.validate(str(checksum_file), "abc")

    assert changed is True
    assert checksum == sha256("abc")


def test_validate_from_file(cs, tmp_path):
    data_file = tmp_path / "data"
    data_file.write_text("content")
    checksum_file = tmp_path / "data.checksum"

    changed, checksum, old = cs.validate_from_file(str(checksum_file), str(data_file))
    assert (changed, checksum, old) == (True, sha256("content"), "")

    cs.write_checksum(str(checksum_file), checksum)
    assert cs.validate_from_file(str(checksum_file), str(data_file))[0] is False


def test_validate_from_file_removes_the_checksum_when_the_data_is_gone(cs, tmp_path):
    checksum_file = tmp_path / "data.checksum"
    checksum_file.write_text("deadbeef\n")

    changed, checksum, old = cs.validate_from_file(str(checksum_file), str(tmp_path / "missing"))

    assert not checksum_file.exists()
    assert (changed, checksum, old) == (True, None, "")


def test_validate_from_file_with_an_empty_checksum_file(cs, tmp_path):
    data_file = tmp_path / "data"
    data_file.write_text("content")
    checksum_file = tmp_path / "data.checksum"
    checksum_file.write_text("")

    assert cs.validate_from_file(str(checksum_file), str(data_file))[0] is True


def test_write_checksum_skips_empty_values(cs, tmp_path):
    checksum_file = tmp_path / "c"
    cs.write_checksum(str(checksum_file), "")
    cs.write_checksum(str(checksum_file), None)
    assert not checksum_file.exists()
    cs.write_checksum(str(checksum_file), "abc")
    assert checksum_file.read_text() == "abc\n"
