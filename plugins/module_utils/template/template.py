# -*- coding: utf-8 -*-

# (c) 2020-2023, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

import json
import traceback

from ansible.module_utils.basic import missing_required_lib

try:
    from jinja2 import Template
except ImportError:
    # Modules that render templates check this first:
    #   if not HAS_JINJA2:
    #       module.fail_json(msg=missing_required_lib("jinja2"), exception=JINJA2_IMPORT_ERROR)
    HAS_JINJA2 = False
    JINJA2_IMPORT_ERROR = traceback.format_exc()
else:
    HAS_JINJA2 = True
    JINJA2_IMPORT_ERROR = None

# from ansible_collections.bodsch.core.plugins.module_utils.checksum import Checksum


class TemplateHandler:
    """Render Jinja2 templates into files for a module."""

    def __init__(self, module):
        self.module = module

    def write_template(self, file_name, template, data):
        """Render `template` with `item=data` into `file_name`."""
        write_template(file_name, template, data)

    def write_when_changed(self, tmp_file, data_file, **kwargs):
        """Placeholder: only logs its arguments and returns None."""
        self.module.log(f"write_when_changed(self, {tmp_file}, {data_file}, {kwargs})")

        # checksum = Checksum(self.module)

        return None


# Kept as a module-level function for compatibility; TemplateHandler.write_template delegates here.
def write_template(file_name, template, data):
    """Render `template` with `item=data` into `file_name`.

    Raises RuntimeError (and writes nothing) if jinja2 is not installed.
    """
    if not HAS_JINJA2:
        raise RuntimeError(missing_required_lib("jinja2"))

    if isinstance(data, dict):
        """
        sort data
        """
        data = json.dumps(data, sort_keys=True)
        if isinstance(data, str):
            data = json.loads(data)

    if isinstance(data, list):
        data = ":".join(data)

    tm = Template(template, trim_blocks=True, lstrip_blocks=True)
    d = tm.render(item=data)

    with open(file_name, "w") as f:
        f.write(d)
