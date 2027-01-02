# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.parse_checksum (plugins/filter/parse_checksum.py).

The checksum decides whether a downloaded release binary is accepted. Picking the line
of another artifact makes every download fail verification; not finding the line
stops the role. Both are tested here with checksum files in the formats that release
pipelines really publish (prometheus promu, goreleaser).
"""

from __future__ import annotations

import pytest
from ansible.errors import AnsibleFilterError

from ansible_collections.bodsch.core.plugins.filter.parse_checksum import FilterModule

parse_checksum = FilterModule().filters()["parse_checksum"]

# promu (prometheus, alertmanager, node_exporter): <name>-<version>.<os>-<arch>.tar.gz, sorted
PROMU = [
    "aaaa  alertmanager-0.25.0.darwin-amd64.tar.gz",
    "bbbb  alertmanager-0.25.0.linux-amd64.tar.gz",
    "cccc  alertmanager-0.25.0.linux-arm64.tar.gz",
    "dddd  alertmanager-0.25.0.linux-armv7.tar.gz",
]

# goreleaser default: <name>_<version>_<Os>_<arch>.tar.gz with a capitalised OS
GORELEASER = [
    "1111  lazygit_0.40.2_Darwin_x86_64.tar.gz",
    "2222  lazygit_0.40.2_Linux_x86_64.tar.gz",
    "3333  lazygit_0.40.2_Linux_arm64.tar.gz",
]


def test_documented_example_without_extension():
    """The EXAMPLES call (no file_extension) found nothing: the pattern demanded that the
    line ends right after the architecture, but every published file has an extension."""
    assert parse_checksum(PROMU, "alertmanager", "linux", "amd64") == "bbbb"


def test_with_extension():
    assert parse_checksum(PROMU, "alertmanager", "linux", "armv7", "tar.gz") == "dddd"


@pytest.mark.parametrize("extension", [None, "tar.gz"])
def test_architecture_is_not_a_prefix_match(extension):
    """amd64 matched linux-amd64v3 when that line came first: the role then verified the
    amd64 download against the v3 checksum and failed on every host."""
    sums = ["1111  node_exporter-1.8.0.linux-amd64v3.tar.gz", "2222  node_exporter-1.8.0.linux-amd64.tar.gz"]
    assert parse_checksum(sums, "node_exporter", "linux", "amd64", extension) == "2222"


def test_os_is_compared_case_insensitively():
    """Documented as case-insensitive, but only the argument was lowered: goreleaser's
    'Linux' in the file name never matched."""
    assert parse_checksum(GORELEASER, "lazygit", "linux", "x86_64", "tar.gz") == "2222"
    assert parse_checksum(GORELEASER, "lazygit", "Linux", "arm64") == "3333"


def test_no_match_fails_with_the_wanted_artifact():
    with pytest.raises(AnsibleFilterError, match="alertmanager.*linux-s390x"):
        parse_checksum(PROMU, "alertmanager", "linux", "s390x")


def test_other_application_is_not_matched():
    sums = ["1111  node_exporter-1.8.0.linux-amd64.tar.gz"]
    with pytest.raises(AnsibleFilterError):
        parse_checksum(sums, "exporter", "linux", "amd64")


def test_input_must_be_a_list():
    with pytest.raises(AnsibleFilterError, match="list"):
        parse_checksum("bbbb  alertmanager-0.25.0.linux-amd64.tar.gz", "alertmanager", "linux", "amd64")
