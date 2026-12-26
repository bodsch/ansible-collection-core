# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.check_mode through main()."""

from __future__ import annotations

import importlib

import pytest

from ansible_collections.bodsch.core.tests.unit.helpers import run_module_main

MODULE = "ansible_collections.bodsch.core.plugins.modules.check_mode"


@pytest.mark.parametrize("check_mode", [False, True])
def test_reports_check_mode(check_mode):
    result = run_module_main(importlib.import_module(MODULE), {"_ansible_check_mode": check_mode})
    assert not result.failed
    assert (result.result["check_mode"], result.result["changed"]) == (check_mode, False)


def test_rejects_parameters():
    result = run_module_main(importlib.import_module(MODULE), {"foo": 1})
    assert result.failed and "Unsupported parameters" in result.result["msg"]
