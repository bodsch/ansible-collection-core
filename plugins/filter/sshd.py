# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

from ansible.errors import AnsibleFilterError
from ansible.utils.display import Display

display = Display()


class FilterModule:
    """Filters for the sshd role: merge_lists, sshd_values."""

    def filters(self):
        return {
            "merge_lists": self.merge_lists,
            "sshd_values": self.sshd_values,
        }

    def merge_lists(self, defaults, data):
        """
        Merge a list of ssh_config Host blocks into the default blocks by ``host``.

        The user's blocks come first, in their order (ssh_config uses the first
        match), followed by the defaults whose ``host`` the user did not define.
        An empty value (``[]``, ``{}``, ``None``) for ``data`` means "no own blocks".
        Neither argument is changed.

        Example::

            {{ ssh_defaults_config | bodsch.core.merge_lists(ssh_config) }}
        """
        if not data:
            data = []

        for arg_name, value in (("defaults", defaults), ("data", data)):
            if not isinstance(value, list):
                raise AnsibleFilterError(
                    f"merge_lists: '{arg_name}' must be a list of dicts with a 'host' key, got {value!r}"
                )
            for entry in value:
                if not isinstance(entry, dict) or "host" not in entry:
                    raise AnsibleFilterError(
                        f"merge_lists: every entry of '{arg_name}' needs a 'host' key, got {entry!r}"
                    )

        user_hosts = {entry["host"] for entry in data}
        result = [dict(entry) for entry in data]
        result.extend(dict(entry) for entry in defaults if entry["host"] not in user_hosts)

        display.vv(f"= result: {result}")

        return result

    def sshd_values(self, data):
        """
        Ersetzt die Keys in einer YAML-Struktur basierend auf einer gegebenen Key-Map.

        :param data: Ansible Datenkonstrukt
        :return: Ansible Datenkonstrukt mit den ersetzten Keys.
        """
        display.vv(f"bodsch.core.sshd_values({data})")

        # Hilfsfunktion zur Rekursion
        def replace_keys(obj):
            """
            :param key_map: Dictionary, das alte Keys mit neuen Keys mappt.
            """
            key_map = {
                "port": "Port",
                "address_family": "AddressFamily",
                "listen_address": "ListenAddress",
                "host_keys": "HostKey",
                "rekey_limit": "RekeyLimit",
                "syslog_facility": "SyslogFacility",
                "log_level": "LogLevel",
                "log_verbose": "LogVerbose",
                "login_grace_time": "LoginGraceTime",
                "permit_root_login": "PermitRootLogin",
                "strict_modes": "StrictModes",
                "max_auth_tries": "MaxAuthTries",
                "max_sessions": "MaxSessions",
                "pubkey_authentication": "PubkeyAuthentication",
                "authorized_keys_file": "AuthorizedKeysFile",
                "authorized_principals_file": "AuthorizedPrincipalsFile",
                "authorized_keys_command": "AuthorizedKeysCommand",
                "authorized_keys_command_user": "AuthorizedKeysCommandUser",
                "hostbased_authentication": "HostbasedAuthentication",
                "hostbased_accepted_algorithms": "HostbasedAcceptedAlgorithms",
                "host_certificate": "HostCertificate",
                "host_key": "HostKey",
                "host_key_agent": "HostKeyAgent",
                "host_key_algorithms": "HostKeyAlgorithms",
                "ignore_user_known_hosts": "IgnoreUserKnownHosts",
                "ignore_rhosts": "IgnoreRhosts",
                "password_authentication": "PasswordAuthentication",
                "permit_empty_passwords": "PermitEmptyPasswords",
                "challenge_response_authentication": "ChallengeResponseAuthentication",
                "kerberos_authentication": "KerberosAuthentication",
                "kerberos_or_local_passwd": "KerberosOrLocalPasswd",
                "kerberos_ticket_cleanup": "KerberosTicketCleanup",
                "kerberos_get_afs_token": "KerberosGetAFSToken",
                "kex_algorithms": "KexAlgorithms",
                "gss_api_authentication": "GSSAPIAuthentication",
                "gss_api_cleanup_credentials": "GSSAPICleanupCredentials",
                "gss_api_strict_acceptor_check": "GSSAPIStrictAcceptorCheck",
                "gss_api_key_exchange": "GSSAPIKeyExchange",
                "use_pam": "UsePAM",
                "allow_agent_forwarding": "AllowAgentForwarding",
                "allow_tcp_forwarding": "AllowTcpForwarding",
                "gateway_ports": "GatewayPorts",
                "x11_forwarding": "X11Forwarding",
                "x11_display_offset": "X11DisplayOffset",
                "x11_use_localhost": "X11UseLocalhost",
                "permit_tty": "PermitTTY",
                "print_motd": "PrintMotd",
                "print_last_log": "PrintLastLog",
                "tcp_keep_alive": "TCPKeepAlive",
                "permituser_environment": "PermitUserEnvironment",
                "compression": "Compression",
                "client_alive_interval": "ClientAliveInterval",
                "client_alive_count_max": "ClientAliveCountMax",
                "ciphers": "Ciphers",
                "deny_groups": "DenyGroups",
                "deny_users": "DenyUsers",
                "macs": "MACs",
                "use_dns": "UseDNS",
                "pid_file": "PidFile",
                "max_startups": "MaxStartups",
                "permit_tunnel": "PermitTunnel",
                "chroot_directory": "ChrootDirectory",
                "version_addendum": "VersionAddendum",
                "banner": "Banner",
                "accept_env": "AcceptEnv",
                "subsystem": "Subsystem",
                "match_users": "Match",
                # ssh_config
                "hash_known_hosts": "HashKnownHosts",
                "send_env": "SendEnv",
                # "": "",
            }

            if isinstance(obj, dict):
                # Ersetze die Keys und rufe rekursiv für die Werte auf
                return {key_map.get(k, k): replace_keys(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                # Falls es eine Liste ist, rekursiv die Elemente bearbeiten
                return [replace_keys(item) for item in obj]
            else:
                return obj

        # Ersetze die Keys im geladenen YAML
        result = replace_keys(data)

        display.v(f"= result: {result}")

        return result
