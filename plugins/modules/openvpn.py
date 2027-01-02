#!/usr/bin/python
# -*- coding: utf-8 -*-

# (c) 2022-2026, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

from __future__ import absolute_import, division, print_function

import os
import re

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.bodsch.core.plugins.module_utils.module_results import finish
from ansible_collections.bodsch.core.plugins.module_utils.pem import first_certificate

# ---------------------------------------------------------------------------------------

DOCUMENTATION = r"""
---
module: openvpn
short_description: Generate OpenVPN tls-auth key or create an Easy-RSA client and inline .ovpn configuration
version_added: "2.0.0"
author:
  - Bodo Schulz (@bodsch) <me+ansible@bodsch.me>

description:
  - Generates an OpenVPN static key (tls-auth / ta.key) using C(openvpn --genkey).
  - Creates an Easy-RSA client certificate (C(build-client-full <user> nopass)) and renders an inline client configuration
    from O(template) into C(<destination_directory>/<username>.ovpn).
  - Supports a marker file via C(creates) to make the operation idempotent.

options:
  state:
    description:
      - Operation mode.
      - C(genkey) generates a static key file using the OpenVPN binary.
      - C(create_user) creates an Easy-RSA client (key/cert) and generates an inline C(.ovpn) file using a template.
      - C(create_user) is deprecated and will be removed in version 3.0.0 of bodsch.core; use
        M(bodsch.core.openvpn_client_certificate) and M(bodsch.core.openvpn_ovpn) instead.
    type: str
    default: genkey
    choices:
      - genkey
      - create_user

  secret:
    description:
      - Destination path for the generated OpenVPN static key.
      - Required with C(state=genkey), not used with C(state=create_user).
      - An existing, non-empty key file is kept; use O(force=true) to generate a new one.
    type: path
    required: false

  username:
    description:
      - Client username to create.
      - Required with C(state=create_user).
    type: str
    required: false

  destination_directory:
    description:
      - Target directory where the generated client configuration C(<username>.ovpn) is written.
      - Required with C(state=create_user).
    type: str
    required: false

  chdir:
    description:
      - Change into this directory before executing commands and accessing the PKI structure.
      - For C(state=create_user), paths are expected relative to this working directory (e.g. C(pki/private), C(pki/issued), C(pki/reqs)).
    type: path
    required: false

  creates:
    description:
      - If this path exists, the module returns early with no changes.
      - With C(state=genkey), the early-return message is C(tls-auth key already created).
      - With C(force=true) and C(creates) set, the marker file is removed before the check.
    type: path
    required: false

  force:
    description:
      - If enabled and C(creates) is set, removes the marker file before checking C(creates).
      - With C(state=genkey), also replaces an existing key file. All clients need the new key afterwards.
    type: bool
    default: false

  easyrsa_directory:
    description:
      - Has no effect and will be removed in version 3.0.0 of bodsch.core.
      - Passing it causes a deprecation warning.
    type: str
    required: false

  template:
    description:
      - Jinja2 template for the client configuration of C(state=create_user); it gets the
        variables C(key) and C(cert).
      - A relative path is relative to O(chdir).
    type: path
    default: /etc/openvpn/client.ovpn.template
    version_added: "2.15.0"

notes:
  - Check mode is not supported.
  - With OpenVPN older than 2.5 (for example 2.4 on Ubuntu 20.04), the module uses the legacy
    C(--genkey --secret <file>) variant; newer versions use C(--genkey secret <file>).

attributes:
  check_mode:
    description: Can run in check_mode and return changed status prediction without modifying target.
    support: none
  diff_mode:
    description: Will return details on what has changed (or possibly needs changing in check_mode), when in diff mode.
    support: none
  platform:
    description: Target OS/families that can be operated against.
    support: full
    platforms: posix
requirements:
  - C(openvpn) binary available on the target for C(state=genkey).
  - C(easyrsa) binary and a working Easy-RSA PKI for C(state=create_user).
  - Python Jinja2 installed on the target for C(state=create_user) (template rendering).
"""

EXAMPLES = r"""
- name: Generate tls-auth key (ta.key)
  bodsch.core.openvpn:
    state: genkey
    secret: /etc/openvpn/ta.key

- name: Generate tls-auth key only if marker does not exist
  bodsch.core.openvpn:
    state: genkey
    secret: /etc/openvpn/ta.key
    creates: /var/lib/openvpn/ta.key.created

- name: Force regeneration by removing marker first
  bodsch.core.openvpn:
    state: genkey
    secret: /etc/openvpn/ta.key
    creates: /var/lib/openvpn/ta.key.created
    force: true

- name: Create Easy-RSA client and write inline .ovpn
  bodsch.core.openvpn:
    state: create_user
    username: alice
    destination_directory: /etc/openvpn/clients
    chdir: /etc/easy-rsa

- name: Create user only if marker does not exist
  bodsch.core.openvpn:
    state: create_user
    username: bob
    destination_directory: /etc/openvpn/clients
    chdir: /etc/easy-rsa
    creates: /var/lib/openvpn/clients/bob.created
"""

RETURN = r"""
changed:
  description:
    - Whether the module changed anything.
  returned: always
  type: bool

failed:
  description:
    - Indicates failure.
  returned: always
  type: bool

result:
  description:
    - For C(state=genkey), contains stdout from the OpenVPN command.
    - For C(state=create_user), contains a status message (or an Easy-RSA output-derived message).
  returned: sometimes
  type: str
  sample:
    - "OpenVPN 2.x.x ...\n..."   # command output example
    - "ovpn file successful written as /etc/openvpn/clients/alice.ovpn"
    - "can not find key or certfile for user alice"

message:
  description:
    - Status message returned by some early-exit paths (e.g. existing request file or marker file).
  returned: sometimes
  type: str
  sample:
    - "tls-auth key already created"
    - "nothing to do."
    - "cert req for user alice exists"
"""

# ---------------------------------------------------------------------------------------


class OpenVPN(object):
    """
    Main Class to implement the Icinga2 API Client
    """

    module = None

    def __init__(self, module):
        """
        Initialize all needed Variables
        """
        self.module = module

        self.state = module.params.get("state")
        self.force = module.params.get("force", False)
        self._secret = module.params.get("secret", None)
        self._username = module.params.get("username", None)

        self._chdir = module.params.get("chdir", None)
        self._creates = module.params.get("creates", None)
        self._destination_directory = module.params.get("destination_directory", None)

        # Only the binary of the requested state is required.
        self._openvpn = module.get_bin_path("openvpn", True) if self.state == "genkey" else None
        self._easyrsa = module.get_bin_path("easyrsa", True) if self.state == "create_user" else None

        self._template = module.params.get("template")

    def _openvpn_older_than(self, major, minor):
        """
        True if ``openvpn --version`` reports a version below ``major.minor``.

        An unknown version counts as current (the current syntax is used).
        """
        rc, out, _err = self.module.run_command([self._openvpn, "--version"], check_rc=False)
        match = re.search(r"OpenVPN (\d+)\.(\d+)", out or "")
        if not match:
            return False
        return (int(match.group(1)), int(match.group(2))) < (major, minor)

    def run(self):
        """
        runner
        """
        result = dict(failed=False, changed=False, ansible_module_results="none")

        if self._chdir:
            os.chdir(self._chdir)

        if self.force and self._creates:
            self.module.log(msg="force mode ...")
            if os.path.exists(self._creates):
                self.module.log(msg="remove {}".format(self._creates))
                os.remove(self._creates)

        if self._creates:
            if os.path.exists(self._creates):
                message = "nothing to do."
                if self.state == "genkey":
                    message = "tls-auth key already created"

                return dict(changed=False, message=message)

        args = []

        if self.state == "genkey":
            # A new ta.key locks out every client: keep an existing key unless forced.
            if not self.force and os.path.isfile(self._secret) and os.path.getsize(self._secret) > 0:
                return dict(changed=False, message="tls-auth key already exists")

            args.append(self._openvpn)
            args.append("--genkey")
            if self._openvpn_older_than(2, 5):
                # OpenVPN < 2.5 (e.g. 2.4.7 on Ubuntu 20.04) only knows `--genkey --secret <file>`.
                args.append("--secret")
            else:
                # 2.5+: `--genkey --secret <file>` is deprecated in favour of `--genkey secret <file>`.
                args.append("secret")
            args.append(self._secret)

        if self.state == "create_user":
            return self.__create_vpn_user()
            # args.append(self._easyrsa)
            # args.append("--batch")
            # args.append("build-client-full")
            # args.append(self._username)
            # args.append("nopass")

        rc, out = self._exec(args)

        result["result"] = "{}".format(out.rstrip())

        if rc == 0:
            os.chmod(self._secret, 0o600)

            result["changed"] = True
        else:
            result["failed"] = True

        return result

    def __create_vpn_user(self):
        """ """
        result = dict(failed=True, changed=False, ansible_module_results="none")
        message = "init function"

        cert_exists = self.__vpn_user_req()

        if cert_exists:
            return dict(
                failed=False,
                changed=False,
                message="cert req for user {} exists".format(self._username),
            )

        args = []

        # rc = 0
        args.append(self._easyrsa)
        args.append("--batch")
        args.append("build-client-full")
        args.append(self._username)
        args.append("nopass")

        rc, out = self._exec(args)

        result["result"] = "{}".format(out.rstrip())

        if rc == 0:
            """ """
            # read key file
            key_file = os.path.join("pki", "private", "{}.key".format(self._username))
            cert_file = os.path.join("pki", "issued", "{}.crt".format(self._username))

            self.module.log(msg="  key_file : '{}'".format(key_file))
            self.module.log(msg="  cert_file: '{}'".format(cert_file))

            if os.path.exists(key_file) and os.path.exists(cert_file):
                """ """
                with open(key_file, "r") as k_file:
                    k_data = k_file.read().rstrip("\n")

                try:
                    cert = first_certificate(cert_file)
                except ValueError as exc:
                    self.module.fail_json(msg=f"invalid client certificate: {exc}")

                # take openvpn client template and fill
                from jinja2 import Template

                try:
                    with open(self._template) as file_:
                        tm = Template(file_.read())
                except OSError as exc:
                    self.module.fail_json(msg=f"cannot read the template {self._template}: {exc.strerror}")
                # self.module.log(msg=json.dumps(data, sort_keys=True))

                d = tm.render(key=k_data, cert=cert)

                destination = os.path.join(
                    self._destination_directory, "{}.ovpn".format(self._username)
                )

                # The file holds the client's private key: create it with 0600, so it is
                # never readable by others, not even until a later chmod.
                fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w") as fp:
                    fp.write(d)
                os.chmod(destination, 0o600)  # an existing file keeps its old mode on open()

                result["failed"] = False
                result["changed"] = True
                message = "ovpn file successful written as {}".format(destination)

            else:
                result["failed"] = True
                message = "can not find key or certfile for user {}".format(
                    self._username
                )

        result["result"] = message

        return result

    def __vpn_user_req(self):
        """ """
        req_file = os.path.join("pki", "reqs", "{}.req".format(self._username))

        if os.path.exists(req_file):
            return True

        return False

    def _exec(self, commands):
        """
        execute shell program
        """
        rc, out, err = self.module.run_command(commands, check_rc=True)

        if int(rc) != 0:
            self.module.log(msg=f"  rc : '{rc}'")
            self.module.log(msg=f"  out: '{out}'")
            self.module.log(msg=f"  err: '{err}'")

        return rc, out


# ===========================================
# Module execution.
#


def main():

    args = dict(
        state=dict(default="genkey", choices=["genkey", "create_user"]),
        force=dict(required=False, default=False, type="bool"),
        secret=dict(required=False, type="path", no_log=False),
        username=dict(required=False, type="str"),
        easyrsa_directory=dict(
            required=False,
            type="str",
            removed_in_version="3.0.0",
            removed_from_collection="bodsch.core",
        ),
        template=dict(required=False, type="path", default="/etc/openvpn/client.ovpn.template"),
        destination_directory=dict(required=False, type="str"),
        chdir=dict(required=False, type="path"),
        creates=dict(required=False, type="path"),
    )
    module = AnsibleModule(
        argument_spec=args,
        supports_check_mode=False,
        required_if=[
            ("state", "genkey", ["secret"]),
            ("state", "create_user", ["username", "destination_directory"]),
        ],
    )

    if module.params["state"] == "create_user":
        module.deprecate(
            "state=create_user is deprecated; use bodsch.core.openvpn_client_certificate "
            "to create the certificate and bodsch.core.openvpn_ovpn to render the .ovpn file.",
            version="3.0.0",
            collection_name="bodsch.core",
        )

    o = OpenVPN(module)
    result = o.run()

    module.log(msg="= result: {}".format(result))

    finish(module, result)


# import module snippets
if __name__ == "__main__":
    main()
