# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""DOCUMENTATION / EXAMPLES / RETURN must match what each module really accepts.

The argument_spec is taken from the running code (main() up to the AnsibleModule
constructor), not parsed from the source, so it is exactly what Ansible validates.

Known, not yet fixed drift is listed in KNOWN_ISSUES and marked xfail(strict=True):
once a module is fixed the test passes unexpectedly and fails the run, as a reminder
to remove the entry.
"""

from __future__ import annotations

import pytest

from ansible.module_utils.parsing.convert_bool import boolean

from ansible_collections.bodsch.core.tests.unit.helpers import (
    capture_module_kwargs,
    doc_strings,
    doc_yaml,
    module_names,
)

MODULES = module_names()

# (test, module) -> reason. Keep this list short; fix the module instead of adding to it.
KNOWN_ISSUES = {
    ("blocks", "deploy_and_activate_remote"): "no DOCUMENTATION/EXAMPLES/RETURN",
    ("argspec", "bash_aliases"): "users suboptions documented, argspec has no options for them",
    ("argspec", "deploy_and_activate_remote"): "no DOCUMENTATION",
    ("argspec", "find_files"): "get_checksum default: spec false, doc true",
    ("argspec", "openvpn"): "chdir/creates: spec str, doc path",
    ("argspec", "openvpn_client_certificate"): "clients: no elements, suboptions not in argspec",
    ("argspec", "openvpn_crl"): "working_dir: spec str, doc path",
    ("argspec", "openvpn_ovpn"): "chdir/creates: spec str, doc path",
    ("argspec", "package_version"): "package_version undocumented; state required/choices drift",
    ("argspec", "sync_directory"): "arguments suboptions not in argspec; paths are str; pattern lists without elements",
    ("argspec", "syslog_cmd"): "parameters: list without elements",
    ("examples", "account_defaults"): "short module name in EXAMPLES",
    ("examples", "bash_aliases"): "short module name in EXAMPLES",
    ("examples", "deploy_and_activate_remote"): "no EXAMPLES",
}


def _params(test):
    result = []
    for name in MODULES:
        reason = KNOWN_ISSUES.get((test, name))
        marks = [pytest.mark.xfail(reason=reason, strict=True)] if reason else []
        result.append(pytest.param(name, id=name, marks=marks))
    return result


def _relpath(name):
    return f"plugins/modules/{name}.py"


def _normalise_default(value, type_):
    if value is None:
        return None
    if type_ == "bool":
        return boolean(value, strict=False)
    if type_ in ("str", "path") and not isinstance(value, str):
        return str(value)
    return value


def _compare_options(doc_options, spec, where):
    """Return a list of human-readable differences between documented options and spec."""
    problems = []
    doc_options = doc_options or {}
    spec = spec or {}

    for name in sorted(set(spec) - set(doc_options)):
        problems.append(f"{where}{name}: in argument_spec but not documented")
    for name in sorted(set(doc_options) - set(spec)):
        problems.append(f"{where}{name}: documented but not in argument_spec")

    for name in sorted(set(spec) & set(doc_options)):
        s = spec[name] or {}
        d = doc_options[name] or {}
        here = f"{where}{name}"

        s_type = s.get("type", "str")
        d_type = d.get("type", "str")
        if callable(s_type):
            s_type = d_type  # custom type checker: nothing to compare
        if s_type != d_type:
            problems.append(f"{here}: type spec={s_type!r} doc={d_type!r}")

        for key, empty in (("required", False), ("elements", None)):
            if s.get(key, empty) != d.get(key, empty):
                problems.append(f"{here}: {key} spec={s.get(key, empty)!r} doc={d.get(key, empty)!r}")

        s_default = _normalise_default(s.get("default"), s_type)
        d_default = _normalise_default(d.get("default"), d_type)
        if s_default != d_default:
            problems.append(f"{here}: default spec={s_default!r} doc={d_default!r}")

        s_choices, d_choices = s.get("choices"), d.get("choices")
        if (s_choices is None) != (d_choices is None) or (
            s_choices is not None and sorted(map(str, s_choices)) != sorted(map(str, d_choices))
        ):
            problems.append(f"{here}: choices spec={s_choices!r} doc={d_choices!r}")

        if sorted(s.get("aliases") or []) != sorted(d.get("aliases") or []):
            problems.append(f"{here}: aliases spec={s.get('aliases')!r} doc={d.get('aliases')!r}")

        if s.get("options") or d.get("suboptions"):
            problems.extend(_compare_options(d.get("suboptions"), s.get("options"), here + "."))

    return problems


@pytest.mark.parametrize("name", _params("blocks"))
def test_doc_blocks_present_and_parse(name):
    raw = doc_strings(_relpath(name))
    for key in ("DOCUMENTATION", "EXAMPLES", "RETURN"):
        assert key in raw, f"{key} missing"
    docs = doc_yaml(_relpath(name))  # raises on invalid YAML
    assert isinstance(docs["DOCUMENTATION"], dict), "DOCUMENTATION is not a mapping"
    assert docs["DOCUMENTATION"].get("module") == name, (
        f"DOCUMENTATION.module is {docs['DOCUMENTATION'].get('module')!r}, expected {name!r}")
    assert isinstance(docs["EXAMPLES"], list), "EXAMPLES is not a list of tasks"
    assert docs["RETURN"] is None or isinstance(docs["RETURN"], dict), "RETURN is not a mapping"


@pytest.mark.parametrize("name", _params("argspec"))
def test_options_match_argument_spec(name):
    spec = capture_module_kwargs(name).get("argument_spec", {})
    doc = doc_yaml(_relpath(name))["DOCUMENTATION"] or {}
    problems = _compare_options(doc.get("options"), spec, "")
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("name", _params("examples"))
def test_examples_use_fqcn_and_known_options(name):
    spec = capture_module_kwargs(name).get("argument_spec", {})
    known = set(spec)
    for opt in spec.values():
        known.update((opt or {}).get("aliases") or [])

    tasks = doc_yaml(_relpath(name))["EXAMPLES"] or []
    fqcn = f"bodsch.core.{name}"
    problems = []
    used = False

    def walk(items):
        nonlocal used
        for task in items or []:
            if not isinstance(task, dict):
                continue
            for block in ("block", "rescue", "always"):
                walk(task.get(block))
            if name in task:
                problems.append(f"task {task.get('name')!r} uses short name {name!r}, use {fqcn!r}")
            args = task.get(fqcn, task.get(name))
            if fqcn in task or name in task:
                used = True
            if isinstance(args, dict):
                for opt in sorted(set(args) - known):
                    problems.append(f"task {task.get('name')!r} uses unknown option {opt!r}")

    walk(tasks)
    if not used:
        problems.append(f"no example task calls {fqcn}")
    assert not problems, "\n".join(problems)
