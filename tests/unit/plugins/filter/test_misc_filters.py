# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""Small filters used across the bodsch collections:

- linked_version (linked_version.py): ``stat_x.stat | bodsch.core.linked_version(install_path, version)``,
  also called with the keywords ``install_path=`` and ``version=``.
- directory_path (directory_path.py): bodsch.cloud nextcloud, list of paths -> [{path: ...}].
- hostname (inventory.py): ``(ansible_facts | default({})) | bodsch.core.hostname(inventory_hostname=...)``.
"""

from __future__ import annotations

from collections.abc import Mapping

import pytest

from ansible.errors import AnsibleFilterError

from ansible_collections.bodsch.core.plugins.filter.directory_path import FilterModule as DirectoryPath
from ansible_collections.bodsch.core.plugins.filter.inventory import FilterModule as Inventory
from ansible_collections.bodsch.core.plugins.filter.linked_version import FilterModule as LinkedVersion

linked_version = LinkedVersion().filters()["linked_version"]
directory_path = DirectoryPath().filters()["directory_path"]
hostname = Inventory().filters()["hostname"]


# --- linked_version ------------------------------------------------------------------


def test_linked_version_true_when_link_points_into_install_path():
    data = {"exists": True, "islnk": True, "path": "/usr/bin/x", "lnk_source": "/opt/x/1.0/x"}
    assert linked_version(data, "/opt/x/1.0", "1.0") is True
    assert linked_version(data, install_path="/opt/x/1.0", version="1.0") is True


def test_linked_version_false_for_other_version_or_missing_file():
    data = {"exists": True, "islnk": True, "path": "/usr/bin/x", "lnk_source": "/opt/x/0.9/x"}
    assert linked_version(data, "/opt/x/1.0", "1.0") is False
    assert linked_version({"exists": False}, "/opt/x/1.0", "1.0") is False


def test_linked_version_plain_file_compares_its_path():
    data = {"exists": True, "islnk": False, "path": "/opt/x/1.0"}
    assert linked_version(data, "/opt/x/1.0", "1.0") is True


# --- directory_path ------------------------------------------------------------------


def test_directory_path():
    assert directory_path(["/var/log/nc", "/srv/data"]) == [{"path": "/var/log/nc"}, {"path": "/srv/data"}]
    assert directory_path([]) == []


def test_directory_path_rejects_non_lists_with_a_filter_error():
    """Used to raise a bare TypeError that claimed it wanted 'a list of dictionaries'."""
    with pytest.raises(AnsibleFilterError, match="directory_path expects a list of paths"):
        directory_path("/var/log/nc")


# --- hostname ------------------------------------------------------------------------


def test_hostname_preference_order():
    assert hostname({"host": "h", "hostname": "hn"}, "inv") == "h"
    assert hostname({"hostname": "hn"}, "inv") == "hn"
    assert hostname({"hostname": ""}, "inv") == "inv"
    assert hostname(None, None, default="fallback") == "fallback"
    assert hostname({"fqdn": "a.example"}, "inv", prefer=["fqdn"]) == "a.example"


class _ReadOnlyFacts(Mapping):
    """A mapping that is not a dict, like the wrappers Ansible hands to filters."""

    def __init__(self, data):
        self._data = data

    def __getitem__(self, key):
        return self._data[key]

    def __iter__(self):
        return iter(self._data)

    def __len__(self):
        return len(self._data)


def test_hostname_accepts_any_mapping():
    assert hostname(_ReadOnlyFacts({"hostname": "hn"}), "inv") == "hn"


def test_hostname_rejects_non_mappings():
    with pytest.raises(AnsibleFilterError, match="hostname expects"):
        hostname(["a"], "inv")


def test_linked_version_without_version():
    """version has no effect; it can be left out."""
    data = {"exists": True, "path": "/usr/bin/x", "lnk_source": "/opt/x/1.0/x"}
    assert linked_version(data, "/opt/x/1.0") is True
