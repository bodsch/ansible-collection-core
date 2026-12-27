# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core.config_bool and string_to_list (plugins/filter/types.py)

config_bool is used in well over a thousand templates across the bodsch collections
(sshd passes arbitrary option values through it), so its behaviour is pinned here:
booleans become true_as / false_as, everything else is returned unchanged.
"""

from __future__ import annotations

import pytest

from ansible_collections.bodsch.core.plugins.filter.types import FilterModule

FILTERS = FilterModule().filters()


def config_bool(data, **kwargs):
    return FILTERS["config_bool"](data, **kwargs)


@pytest.mark.parametrize(
    "value, expected",
    [(True, "yes"), (False, "no")],
)
def test_config_bool_defaults(value, expected):
    assert config_bool(value) == expected


def test_config_bool_custom_strings():
    assert config_bool(True, true_as="on", false_as="off") == "on"
    assert config_bool(False, true_as="on", false_as="off") == "off"


@pytest.mark.parametrize("value", ["prohibit-password", 22, 0, 1, "", None, ["a"]])
def test_config_bool_passes_other_values_through(value):
    """0 / 1 are ints, not booleans, and stay as they are."""
    assert config_bool(value) == value


@pytest.mark.parametrize(
    "value, expected",
    [("a", ["a"]), (5, ["5"]), (["a", "b"], ["a", "b"]), (None, []), ({"a": 1}, [])],
)
def test_string_to_list(value, expected):
    assert FILTERS["string_to_list"](value) == expected


@pytest.mark.parametrize("value", [True, False])
def test_string_to_list_ignores_booleans(value):
    """A boolean counts as int in Python and became ["True"] / ["False"]; it is not a value to wrap."""
    assert FILTERS["string_to_list"](value) == []
