# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""Shared helpers for the unit tests of bodsch.core.

Nothing in here imports a plugin at module level, so collecting the tests never
fails because of a broken plugin: each test reports its own module.
"""

from __future__ import annotations

import ast
import contextlib
import importlib
import functools
import os
import subprocess
import sys

import yaml

COLLECTION_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PLUGINS = os.path.join(COLLECTION_ROOT, "plugins")
PACKAGE = "ansible_collections.bodsch.core.plugins"

# Directories inside plugins/ that hold no live code (kept for reference only).
EXCLUDED_DIRS = {"obsolete", "__pycache__"}
# Parked copies of old code, never tested.
EXCLUDED_SUFFIXES = ("save", "obsolate", "obsolete")

# Oldest supported Python per side, derived from the supported platforms:
# managed nodes: Debian 12 (3.11) / Ubuntu 22.04 (3.10); controller: ansible-core >= 2.17 needs 3.10.
MIN_TARGET_PYTHON = (3, 10)
MIN_CONTROLLER_PYTHON = (3, 10)


@functools.lru_cache(maxsize=None)
def tracked_files():
    """Repo-relative paths committed to git, or None outside a git checkout.

    Work in progress that is not committed yet is not tested: locally the tests then
    see the same files as CI. Without git (e.g. an exported tree) everything counts.
    """
    try:
        out = subprocess.run(
            ["git", "-C", COLLECTION_ROOT, "ls-files", "-z", "plugins"],
            check=True, capture_output=True, text=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return frozenset(path for path in out.split("\0") if path)


def in_scope(relpath):
    """True for plugin files under review: committed to git and not parked."""
    if relpath.lower().endswith(EXCLUDED_SUFFIXES):
        return False
    if set(relpath.split(os.sep)) & EXCLUDED_DIRS:
        return False
    tracked = tracked_files()
    return tracked is None or relpath in tracked


def plugin_files(subdir, extensions):
    """Repo-relative paths below plugins/<subdir> with one of `extensions`, in scope only."""
    base = os.path.join(PLUGINS, subdir)
    result = []
    for root, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS)
        for name in sorted(files):
            relpath = os.path.relpath(os.path.join(root, name), COLLECTION_ROOT)
            if name.endswith(extensions) and name != "__init__.py" and in_scope(relpath):
                result.append(relpath)
    return result


def python_files(subdir):
    """Return the repo-relative paths of all in-scope .py files below plugins/<subdir>."""
    return plugin_files(subdir, (".py",))


def module_names():
    """Names of all modules in plugins/modules (without obsolete/)."""
    return [os.path.splitext(os.path.basename(p))[0] for p in python_files("modules")]


def action_doc_module(module_name):
    """True if plugins/modules/<name>.py only documents the action plugin of the same name.

    Such a file has DOCUMENTATION but no main(); the options are read by the action plugin.
    """
    if not os.path.isfile(os.path.join(PLUGINS, "action", f"{module_name}.py")):
        return False
    tree = ast.parse(read_source(f"plugins/modules/{module_name}.py"))
    return not any(isinstance(n, ast.FunctionDef) and n.name == "main" for n in tree.body)


def action_arguments(action_name):
    """Names of the task arguments plugins/action/<name>.py reads: args.get("x") and args["x"]."""
    tree = ast.parse(read_source(f"plugins/action/{action_name}.py"))
    names = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get"
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "args"
                and node.args and isinstance(node.args[0], ast.Constant)):
            names.add(node.args[0].value)
        elif (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "args"
                and isinstance(node.slice, ast.Constant)):
            names.add(node.slice.value)
    return names


def import_name(relpath):
    """plugins/modules/foo.py -> ansible_collections.bodsch.core.plugins.modules.foo"""
    stem = os.path.splitext(relpath)[0]
    return "ansible_collections.bodsch.core." + stem.replace(os.sep, ".")


def read_source(relpath):
    with open(os.path.join(COLLECTION_ROOT, relpath), encoding="utf-8") as fh:
        return fh.read()


def doc_strings(relpath):
    """Return {DOCUMENTATION, EXAMPLES, RETURN} as raw strings, read via ast (no import)."""
    tree = ast.parse(read_source(relpath), filename=relpath)
    result = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in ("DOCUMENTATION", "EXAMPLES", "RETURN") and isinstance(node.value, ast.Constant):
                result[name] = node.value.value
    return result


def doc_yaml(relpath):
    """Parse DOCUMENTATION/EXAMPLES/RETURN as YAML. Missing blocks are None."""
    raw = doc_strings(relpath)
    return {key: (yaml.safe_load(raw[key]) if raw.get(key) is not None else None)
            for key in ("DOCUMENTATION", "EXAMPLES", "RETURN")}


class _ArgSpecCaptured(Exception):
    def __init__(self, kwargs):
        super().__init__("argument_spec captured")
        self.kwargs = kwargs


def capture_module_kwargs(module_name):
    """Import plugins/modules/<module_name> and return the kwargs main() passes to AnsibleModule.

    AnsibleModule.__init__ is replaced for the duration of the call, so main() stops at
    the constructor; nothing of the module's logic runs.
    """
    from ansible.module_utils import basic

    mod = importlib.import_module(f"{PACKAGE}.modules.{module_name}")

    def fake_init(self, *args, **kwargs):
        if args:
            kwargs = dict(kwargs, argument_spec=args[0])
        raise _ArgSpecCaptured(kwargs)

    original = basic.AnsibleModule.__init__
    basic.AnsibleModule.__init__ = fake_init
    try:
        mod.main()
    except _ArgSpecCaptured as captured:
        return captured.kwargs
    finally:
        basic.AnsibleModule.__init__ = original
    raise AssertionError(f"{module_name}: main() returned without creating an AnsibleModule")


@contextlib.contextmanager
def blocked_imports(names):
    """Make `import <name>` (and its submodules) raise ImportError, like on a bare target.

    Only the plugins should see the libraries as missing, not ansible-core itself: on the
    controller, importing AnsibleModule for the first time pulls in jinja2. So load
    Ansible's own entry points before blocking anything.
    """
    importlib.import_module("ansible.module_utils.basic")
    for controller_part in ("ansible.plugins.filter", "ansible.plugins.lookup", "ansible.plugins.action"):
        try:
            importlib.import_module(controller_part)
        except ImportError:
            pass  # ansible-test's module context ships only ansible.module_utils, like a target
    saved = {}
    for key in list(sys.modules):
        if key in names or key.split(".")[0] in names or key.startswith(PACKAGE):
            saved[key] = sys.modules.pop(key)
    for name in names:
        sys.modules[name] = None  # import machinery raises ImportError for None entries
    try:
        yield
    finally:
        for key in list(sys.modules):
            if key in names or key.split(".")[0] in names or key.startswith(PACKAGE):
                del sys.modules[key]
        sys.modules.update(saved)


class FakeModule:
    """Minimal stand-in for AnsibleModule, for testing a module's run() without Ansible."""

    def __init__(self, params, check_mode=False, diff=False, missing_bins=()):
        self.params = params
        # Programs that are not installed. get_bin_path and run_command treat them like
        # the real AnsibleModule does, so the code's "tool missing" paths are reachable.
        self.missing_bins = set(missing_bins)
        self.check_mode = check_mode
        self._diff = diff
        self.fail_args = None
        self.warnings = []
        self.commands = []
        self.command_results = []  # queue of (rc, out, err); default (0, "", "")

    def log(self, *args, **kwargs):
        pass

    def debug(self, *args, **kwargs):
        pass

    def warn(self, msg):
        self.warnings.append(msg)

    def set_owner_if_different(self, path, owner, changed, diff=None, expand=True):
        return changed

    def set_group_if_different(self, path, group, changed, diff=None, expand=True):
        return changed

    def set_mode_if_different(self, path, mode, changed, diff=None, expand=True):
        return changed

    def get_bin_path(self, name, required=False, opt_dirs=None):
        if os.path.basename(name) in self.missing_bins:
            if required:
                self.fail_json(msg=f"Failed to find required executable \"{name}\" in paths: /usr/bin")
            return None
        return f"/usr/bin/{name}"

    def run_command(self, cmd, check_rc=False, **kwargs):
        self.commands.append(cmd)
        if isinstance(cmd, (list, tuple)) and os.path.basename(str(cmd[0])) in self.missing_bins:
            # The real run_command never returns 127 for a missing program: it catches the
            # OSError and fails the module itself (handle_exceptions=True).
            self.fail_json(rc=2, msg=f"[Errno 2] No such file or directory: b'{cmd[0]}'", cmd=" ".join(map(str, cmd)))
        if self.command_results:
            return self.command_results.pop(0)
        return 0, "", ""

    def fail_json(self, **kwargs):
        self.fail_args = kwargs
        raise SystemExit(kwargs.get("msg"))


class ModuleExit(Exception):
    """Raised instead of exit_json/fail_json; `result` holds the kwargs, `failed` tells which."""

    def __init__(self, result, failed):
        super().__init__(result.get("msg"))
        self.result = result
        self.failed = failed


@contextlib.contextmanager
def _module_args(args):
    try:  # ansible-core >= 2.19
        from ansible.module_utils.testing import patch_module_args
    except ImportError:
        import json
        from unittest import mock
        from ansible.module_utils import basic

        payload = json.dumps({"ANSIBLE_MODULE_ARGS": args}).encode()
        with mock.patch.object(basic, "_ANSIBLE_ARGS", payload):
            yield
    else:
        with patch_module_args(args):
            yield


def run_module_main(module, args):
    """Run module.main() end to end with `args`; return the ModuleExit it ends with.

    Goes through the real AnsibleModule (argspec parsing included); only
    exit_json/fail_json are replaced so the test process does not exit.
    """
    from unittest import mock
    from ansible.module_utils import basic

    def exit_json(self, **kwargs):
        raise ModuleExit(kwargs, failed=False)

    def fail_json(self, msg, **kwargs):
        # The real fail_json also puts failed=True into the output.
        raise ModuleExit(dict(kwargs, msg=msg, failed=True), failed=True)

    with _module_args(args), \
            mock.patch.object(basic.AnsibleModule, "exit_json", exit_json), \
            mock.patch.object(basic.AnsibleModule, "fail_json", fail_json):
        try:
            module.main()
        except ModuleExit as result:
            return result
    raise AssertionError("main() returned without exit_json/fail_json")


def deprecations(monkeypatch):
    """Return a callable that lists the deprecation messages recorded by modules.

    Once a test imports controller code, ansible-core (2.19+) sets
    ``_internal.is_controller`` and sends deprecations to Display instead of the
    module's list; reset it so the module side is what the test sees.
    """
    from ansible.module_utils.common import warnings

    try:
        from ansible.module_utils import _internal
    except ImportError:  # ansible-core < 2.19 has no controller switch
        pass
    else:
        monkeypatch.setattr(_internal, "is_controller", False, raising=False)

    return lambda: [str(d) for d in warnings.get_deprecation_messages()]
