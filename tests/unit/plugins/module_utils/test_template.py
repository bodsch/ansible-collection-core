# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""bodsch.core module_utils/template/template"""

from __future__ import annotations

import importlib

import pytest

from ansible_collections.bodsch.core.tests.unit.helpers import FakeModule, blocked_imports

MODULE = "ansible_collections.bodsch.core.plugins.module_utils.template.template"
TEMPLATE = "{% for k in item.split(':') %}\n{{ k }}\n{% endfor %}\n"


def test_imports_without_jinja2_and_reports_it():
    with blocked_imports(("jinja2",)):
        mod = importlib.import_module(MODULE)
        assert mod.HAS_JINJA2 is False
        assert "jinja2" in mod.JINJA2_IMPORT_ERROR


@pytest.mark.parametrize("api", ["function", "class"])
def test_rendering_without_jinja2_raises_clear_error_and_writes_nothing(tmp_path, api):
    target = tmp_path / "out.txt"
    with blocked_imports(("jinja2",)):
        mod = importlib.import_module(MODULE)
        with pytest.raises(RuntimeError, match="jinja2"):
            if api == "function":
                mod.write_template(str(target), TEMPLATE, ["a", "b"])
            else:
                mod.TemplateHandler(FakeModule({})).write_template(str(target), TEMPLATE, ["a", "b"])
    assert not target.exists()


@pytest.mark.parametrize("api", ["function", "class"])
def test_rendering_with_jinja2(tmp_path, api):
    mod = importlib.import_module(MODULE)
    target = tmp_path / "out.txt"
    if api == "function":
        mod.write_template(str(target), TEMPLATE, ["a", "b"])
    else:
        mod.TemplateHandler(FakeModule({})).write_template(str(target), TEMPLATE, ["a", "b"])
    assert target.read_text() == "a\nb\n"
