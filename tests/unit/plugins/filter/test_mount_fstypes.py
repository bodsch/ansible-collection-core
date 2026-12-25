# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.fstypes filter (plugins/filter/mount_fstypes.py)

Used by the mount role: ``mount_devices | bodsch.core.fstypes``. ``fstype`` is required
for every entry of mount_devices (see roles/mount/README.md).
"""

from __future__ import annotations

import pytest

from ansible.errors import AnsibleFilterError

from ansible_collections.bodsch.core.plugins.filter.mount_fstypes import FilterModule


def fstypes(data):
    return FilterModule().filters()["fstypes"](data)


def test_returns_the_fstypes_in_order():
    devices = [
        {"source": "/dev/sda1", "mountpoint": "/", "fstype": "ext4"},
        {"source": "nas:/data", "mountpoint": "/data", "fstype": "nfs4"},
    ]
    assert fstypes(devices) == ["ext4", "nfs4"]


@pytest.mark.parametrize("empty", [[], None])
def test_no_devices(empty):
    assert fstypes(empty) == []


def test_missing_fstype_names_the_entry():
    """Used to fail with a bare KeyError: 'fstype'."""
    devices = [{"source": "nas:/data", "mountpoint": "/data"}]
    with pytest.raises(AnsibleFilterError, match=r"fstypes: .*'/data'.*fstype"):
        fstypes(devices)


@pytest.mark.parametrize("data", ["ext4", {"fstype": "ext4"}, ["ext4"]])
def test_invalid_input_raises_filter_error(data):
    with pytest.raises(AnsibleFilterError, match="fstypes"):
        fstypes(data)
