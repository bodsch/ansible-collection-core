# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""meta/argument_specs.yml of every role matches its defaults/main.yml.

The specs are what ansible-doc -t role shows, and Ansible validates the role variables
against them on every role call. So:

- every variable of defaults/main.yml is documented, and nothing else;
- a documented C(default) equals the value in defaults/main.yml;
- the role defaults themselves pass the validation.
"""

from __future__ import annotations

import glob
import os
import subprocess

import pytest
import yaml
from ansible.module_utils.common.arg_spec import ArgumentSpecValidator

from ansible_collections.bodsch.core.tests.unit.helpers import COLLECTION_ROOT

ROLES_DIR = os.path.join(COLLECTION_ROOT, "roles")


def _tracked_roles():
    try:
        out = subprocess.run(
            ["git", "-C", COLLECTION_ROOT, "ls-files", "roles/*/meta/argument_specs.yml"],
            check=True, capture_output=True, text=True,
        ).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        out = glob.glob("roles/*/meta/argument_specs.yml", root_dir=COLLECTION_ROOT)
    return sorted(path.split("/")[1] for path in out)


ROLES = _tracked_roles()


def _load(role):
    with open(os.path.join(ROLES_DIR, role, "meta", "argument_specs.yml"), encoding="utf-8") as fh:
        options = yaml.safe_load(fh)["argument_specs"]["main"]["options"]
    defaults_file = glob.glob(os.path.join(ROLES_DIR, role, "defaults", "main.y*ml"))[0]
    with open(defaults_file, encoding="utf-8") as fh:
        defaults = yaml.safe_load(fh) or {}
    return options, defaults


@pytest.mark.parametrize("role", ROLES)
def test_specs_cover_exactly_the_defaults(role):
    options, defaults = _load(role)
    assert sorted(options) == sorted(defaults), (
        f"undocumented: {sorted(set(defaults) - set(options))}, unknown: {sorted(set(options) - set(defaults))}")


@pytest.mark.parametrize("role", ROLES)
def test_documented_defaults_match(role):
    options, defaults = _load(role)
    wrong = {name: (spec["default"], defaults[name])
             for name, spec in options.items() if "default" in spec and spec["default"] != defaults.get(name)}
    assert not wrong, f"documented default != defaults/main.yml: {wrong}"


@pytest.mark.parametrize("role", ROLES)
def test_role_defaults_pass_the_validation(role):
    options, defaults = _load(role)
    spec = {name: {k: v for k, v in o.items() if k in ("type", "elements", "default", "choices")}
            for name, o in options.items()}
    result = ArgumentSpecValidator(spec).validate(defaults)
    assert not result.error_messages, result.error_messages
