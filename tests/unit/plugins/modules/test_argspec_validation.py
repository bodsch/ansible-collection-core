# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""What the argument specs accept and reject.

The argspec is captured from each module's main() and run through ansible-core's own
ArgumentSpecValidator, the same code AnsibleModule uses. So these tests show what a
playbook author gets: which input fails, which is converted, which is only warned about.
"""

from __future__ import annotations

import os

from ansible.module_utils.common.arg_spec import ArgumentSpecValidator

from ansible_collections.bodsch.core.tests.unit.helpers import capture_module_kwargs


def _validate(module, params):
    kwargs = capture_module_kwargs(module)
    validator = ArgumentSpecValidator(
        kwargs["argument_spec"],
        mutually_exclusive=kwargs.get("mutually_exclusive"),
        required_together=kwargs.get("required_together"),
        required_one_of=kwargs.get("required_one_of"),
        required_if=kwargs.get("required_if"),
        required_by=kwargs.get("required_by"),
    )
    return validator.validate(params)


def _errors(result):
    return " | ".join(result.error_messages)


# --- bash_aliases: users are validated -------------------------------------------------

def test_bash_aliases_user_defaults_are_filled_in():
    result = _validate("bash_aliases", {"users": [{"name": "alice"}]})

    assert not result.error_messages, _errors(result)
    user = result.validated_parameters["users"][0]
    assert user["aliases_filename"] == ".bash_aliases"
    assert user["functions_filename"] == ".bash_functions"
    assert user["bashrc_filename"] == ".bashrc"
    assert user["manage_bashrc"] is True
    assert user["aliases"] == [] and user["functions"] == []


def test_bash_aliases_rejects_unknown_user_key():
    result = _validate("bash_aliases", {"users": [{"name": "alice", "aliasses": []}]})

    assert "aliasses" in _errors(result)


def test_bash_aliases_alias_needs_a_command():
    result = _validate("bash_aliases", {"users": [{"name": "alice", "aliases": [{"alias": "ll"}]}]})

    assert "command" in _errors(result)


def test_bash_aliases_function_needs_content():
    result = _validate("bash_aliases", {"users": [{"name": "alice", "functions": [{"name": "mkcd"}]}]})

    assert "content" in _errors(result)


# --- sync_directory: arguments are real booleans -------------------------------------

def test_sync_directory_arguments_are_booleans():
    """'no' as a string used to be bool('no') == True, so purge ran when the user said no."""
    result = _validate("sync_directory", {
        "source_directory": "/src",
        "destination_directory": "/dst",
        "arguments": {"purge": "no", "create": "yes"},
    })

    assert not result.error_messages, _errors(result)
    arguments = result.validated_parameters["arguments"]
    assert arguments["purge"] is False
    assert arguments["create"] is True
    assert arguments["verbose"] is False


def test_sync_directory_rejects_unknown_argument():
    result = _validate("sync_directory", {
        "source_directory": "/src",
        "destination_directory": "/dst",
        "arguments": {"purgee": True},
    })

    assert "purgee" in _errors(result)


def test_sync_directory_paths_and_patterns():
    result = _validate("sync_directory", {
        "source_directory": "~/src",
        "destination_directory": "$HOME/dst",
        "include_pattern": ["^a", 1],
    })

    assert not result.error_messages, _errors(result)
    params = result.validated_parameters
    assert params["source_directory"] == os.path.expanduser("~/src")
    assert params["destination_directory"] == os.path.expandvars("$HOME/dst")
    assert params["include_pattern"] == ["^a", "1"]


# --- openvpn_client_certificate: whole role dicts stay accepted ---------------------

def test_openvpn_client_certificate_accepts_role_client_dicts():
    """The openvpn role passes its full client definitions; the module uses name and state."""
    client = {
        "name": "roadrunner_one", "state": "present", "roadrunner": True,
        "static_ip": "10.8.3.10", "tls_auth": {"enabled": True},
    }
    result = _validate("openvpn_client_certificate", {"clients": [client]})

    assert not result.error_messages, _errors(result)
    assert result.validated_parameters["clients"] == [client]


def test_openvpn_client_certificate_rejects_non_dict_clients():
    result = _validate("openvpn_client_certificate", {"clients": ["roadrunner_one"]})

    assert result.error_messages


# --- path options expand ~ and variables -------------------------------------------

def test_openvpn_path_options_are_expanded():
    for module, params in (
        ("openvpn", {"secret": "/etc/openvpn/ta.key", "chdir": "~/easy-rsa", "creates": "~/marker"}),
        ("openvpn_ovpn", {"username": "alice", "destination_directory": "/tmp", "chdir": "~/easy-rsa", "creates": "~/marker"}),
        ("openvpn_crl", {"state": "renew", "pki_dir": "/etc/easy-rsa/pki", "working_dir": "~/easy-rsa"}),
    ):
        result = _validate(module, params)
        assert not result.error_messages, (module, _errors(result))
        for key in ("chdir", "creates", "working_dir"):
            if key in params:
                assert result.validated_parameters[key] == os.path.expanduser(params[key]), (module, key)


# --- syslog_cmd: parameters are strings ---------------------------------------------

def test_syslog_cmd_parameters_are_strings():
    result = _validate("syslog_cmd", {"parameters": ["--version", 5]})

    assert not result.error_messages, _errors(result)
    assert result.validated_parameters["parameters"] == ["--version", "5"]


# --- package_version: the unused option is deprecated --------------------------------

def test_package_version_option_is_deprecated():
    result = _validate("package_version", {"package_name": "nano", "package_version": "1.0"})

    assert not result.error_messages, _errors(result)
    deprecations = [d for d in result._deprecations if "package_version" in d["msg"]]
    assert deprecations, result._deprecations
    assert deprecations[0]["collection_name"] == "bodsch.core"


def test_package_version_without_the_option_has_no_warning():
    result = _validate("package_version", {"package_name": "nano"})

    assert not result.error_messages, _errors(result)
    assert not result._deprecations
    assert result.validated_parameters["state"] == "available"
