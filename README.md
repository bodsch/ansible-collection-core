# Ansible Collection - bodsch.core

Documentation for the collection.

This collection aims to offer an set of ansible modules or helper functions.
It also ships the roles listed below, which use them.

## Supported platforms

Tested on

* ArchLinux
* Debian based
    - Debian 12 / 13
    - Ubuntu 22.04 / 24.04

> **RedHat-based systems are no longer officially supported! May work, but does not have to.**

Modules and module utils need Python 3.10 or newer on the managed node.

## Requirements & Dependencies

- `ansible-core` 2.17 or newer.
- Collections (installed with this collection by `ansible-galaxy`):
  `ansible.utils`, `ansible.posix`, `community.general` (>= 10.5).

Python libraries are **not** installed by `ansible-galaxy`. Only the features
listed here need them:

| Library | Where | Needed by |
|:--------|:------|:----------|
| `dnspython` | controller | filter `bodsch.core.dns_lookup` |
| `dirsync` | managed node | module `bodsch.core.sync_directory` |
| `cryptography` | managed node | module `bodsch.core.openvpn_crl` with `state: status` |
| `jinja2` | managed node | module `bodsch.core.openvpn` with `state: create_user`, module `bodsch.core.openvpn_ovpn` with `state: present` |
| `python3-apt` | managed node | module `bodsch.core.package_version` on Debian based systems |
| `passlib`, `bcrypt` | managed node | module util `passlib_bcrypt5_compat` (only for code that imports it) |

```bash
# controller
pip install dnspython
```

## Included content


### Roles

| Role                                                                       | Build State | Description |
|:---------------------------------------------------------------------------| :---------: | :----       |
| [bodsch.core.pacman](./roles/pacman/README.md)                             | [![GitHub Workflow Status](https://img.shields.io/github/actions/workflow/status/bodsch/ansible-collection-core/pacman.yml?branch=main)][pacman] | Ansible role to configure pacman. |
| [bodsch.core.fail2ban](./roles/fail2ban/README.md)                         | [![GitHub Workflow Status](https://img.shields.io/github/actions/workflow/status/bodsch/ansible-collection-core/fail2ban.yml?branch=main)][fail2ban] | Installs and configure fail2ban |
| [bodsch.core.syslog_ng](./roles/syslog_ng/README.md)                       | [![GitHub Workflow Status](https://img.shields.io/github/actions/workflow/status/bodsch/ansible-collection-core/syslog_ng.yml?branch=main)][syslog_ng] | Installs and configures a classic syslog-ng service for processing log files away from journald. |
| [bodsch.core.logrotate](./roles/logrotate/README.md)                       | [![GitHub Workflow Status](https://img.shields.io/github/actions/workflow/status/bodsch/ansible-collection-core/logrotate.yml?branch=main)][logrotate] | Installs logrotate and provides an easy way to setup additional logrotate scripts |
| [bodsch.core.mount](./roles/mount/README.md)                               | [![GitHub Workflow Status](https://img.shields.io/github/actions/workflow/status/bodsch/ansible-collection-core/mount.yml?branch=main)][mount] | Manage generic mountpoints |
| [bodsch.core.openvpn](./roles/openvpn/README.md)                           | [![GitHub Workflow Status](https://img.shields.io/github/actions/workflow/status/bodsch/ansible-collection-core/openvpn.yml?branch=main)][openvpn] | Ansible role to install and configure openvpn server. |
| [bodsch.core.sysctl](./roles/sysctl/README.md)                             | [![GitHub Workflow Status](https://img.shields.io/github/actions/workflow/status/bodsch/ansible-collection-core/sysctl.yml?branch=main)][sysctl] | Ansible role to configure sysctl. |
| [bodsch.core.sshd](./roles/sshd/README.md)                                 | [![GitHub Workflow Status](https://img.shields.io/github/actions/workflow/status/bodsch/ansible-collection-core/sshd.yml?branch=main)][sshd] | Ansible role to configure sshd. |
| [bodsch.core.bash_aliases](./roles/bash_aliases/README.md)                 | [![GitHub Workflow Status](https://img.shields.io/github/actions/workflow/status/bodsch/ansible-collection-core/bash_aliases.yml?branch=main)][bash_aliases] | Ansible role to manage bash aliases and functions. |

[pacman]: https://github.com/bodsch/ansible-collection-core/actions/workflows/pacman.yml
[fail2ban]: https://github.com/bodsch/ansible-collection-core/actions/workflows/fail2ban.yml
[syslog_ng]: https://github.com/bodsch/ansible-collection-core/actions/workflows/syslog_ng.yml
[logrotate]: https://github.com/bodsch/ansible-collection-core/actions/workflows/logrotate.yml
[mount]: https://github.com/bodsch/ansible-collection-core/actions/workflows/mount.yml
[openvpn]: https://github.com/bodsch/ansible-collection-core/actions/workflows/openvpn.yml
[sysctl]: https://github.com/bodsch/ansible-collection-core/actions/workflows/sysctl.yml
[sshd]: https://github.com/bodsch/ansible-collection-core/actions/workflows/sshd.yml
[bash_aliases]: https://github.com/bodsch/ansible-collection-core/actions/workflows/bash_aliases.yml

### Modules

| Name                      | Description |
|:--------------------------|:----|
| [bodsch.core.aur](./plugins/modules/aur.py)                                         | Installing packages for ArchLinux with aur |
| [bodsch.core.yay](./plugins/modules/yay.py)                                         | Install, upgrade or remove ArchLinux packages with the yay AUR helper |
| [bodsch.core.check_mode](./plugins/modules/check_mode.py)                           | Replacement for `ansible_check_mode`. |
| [bodsch.core.facts](./plugins/modules/facts.py)                                     | Creates a facts file for ansible. |
| [bodsch.core.remove_ansible_backups](./plugins/modules/remove_ansible_backups.py)   | Remove older backup files created by ansible |
| [bodsch.core.package_version](./plugins/modules/package_version.py)                 | Attempts to determine the version of a package to be installed or already installed. |
| [bodsch.core.sync_directory](./plugins/modules/sync_directory.py)                   | Syncronises directories similar to rsync |
| [bodsch.core.easyrsa](./plugins/modules/easyrsa.py)                                 | Manage a Public Key Infrastructure (PKI) using EasyRSA. |
| [bodsch.core.openvpn_client_certificate](./plugins/modules/openvpn_client_certificate.py) | Manage OpenVPN client certificates using EasyRSA. |
| [bodsch.core.openvpn_crl](./plugins/modules/openvpn_crl.py)                         | Manage and inspect an OpenVPN certificate revocation list. |
| [bodsch.core.openvpn_ovpn](./plugins/modules/openvpn_ovpn.py)                       | Create or remove an inline OpenVPN client configuration (`.ovpn`) from Easy-RSA client credentials. |
| [bodsch.core.openvpn](./plugins/modules/openvpn.py)                                 | Generate an OpenVPN tls-auth key or create an Easy-RSA client with an inline `.ovpn` configuration. |
| [bodsch.core.openvpn_version](./plugins/modules/openvpn_version.py)                 | Read the installed OpenVPN version. |
| [bodsch.core.pip_requirements](./plugins/modules/pip_requirements.py)               | This modules creates an requirement file to install python modules via pip. |
| [bodsch.core.syslog_cmd](./plugins/modules/syslog_cmd.py)                           | Run syslog-ng with arbitrary command-line parameters |
| [bodsch.core.apt_sources](./plugins/modules/apt_sources.py)                         | Manage APT deb822 (.sources) repositories with repo-specific keyrings. |
| [bodsch.core.deploy_and_activate](./plugins/action/deploy_and_activate.py)          | Deploy versioned binaries and activate them via symlinks (action plugin, called like a module). |
| [bodsch.core.deploy_and_activate_remote](./plugins/modules/deploy_and_activate_remote.py) | Remote worker of the `bodsch.core.deploy_and_activate` action plugin; not meant to be called directly. |
| [bodsch.core.account_defaults](./plugins/modules/account_defaults.py)               | Resolve account defaults and primary group information. |
| [bodsch.core.bash_aliases](./plugins/modules/bash_aliases.py)                       | Ansible module to manage bash aliases and functions for many users efficiently. |
| [bodsch.core.find_files](./plugins/modules/find_files.py)                           | Ansible module to collect file status information for multiple paths. |
| [bodsch.core.directories](./plugins/modules/directories.py)                         | Ansible module to create a tree of directories with per-path ownership and permissions. |


### Module utils

Import them as `ansible_collections.bodsch.core.plugins.module_utils.<name>`.
Usage examples are in [plugins/README.md](./plugins/README.md).

| Name                      | Description |
|:--------------------------|:----|
| [atomic_file](./plugins/module_utils/atomic_file.py)                       | atomic file replacement. Keeps the mode of an existing file; new files are created like `open()` (0666 minus umask). |
| [checksum](./plugins/module_utils/checksum.py)                             | Calculate checksums of data and files and validate them against a stored checksum file. |
| [crypto_utils](./plugins/module_utils/crypto_utils.py)                     | Certificate and CRL helpers modelled on `community.crypto` (needs `cryptography`). |
| [deb822_repo](./plugins/module_utils/deb822_repo.py)                       | Manage APT deb822 `.sources` files and their keyrings. |
| [diff](./plugins/module_utils/diff.py)                                     | Side-by-side diffs of texts and files. |
| [directory](./plugins/module_utils/directory.py)                           | Create directories and directory trees, read and fix ownership and modes. |
| [dns_lookup](./plugins/module_utils/dns_lookup.py)                         | Resolve A and AAAA records (needs `dnspython`). |
| [easyrsa](./plugins/module_utils/easyrsa.py)                               | Wrapper around the `easyrsa` command line tool. |
| [file](./plugins/module_utils/file.py)                                     | Create links, remove files, change modes. |
| [lists](./plugins/module_utils/lists.py)                                   | Find values in lists and compare two lists. |
| [module_results](./plugins/module_utils/module_results.py)                 | Aggregate per-item module results into combined state/changed/failed maps. |
| [pem](./plugins/module_utils/pem.py)                                       | Extract PEM certificate blocks from text or a file (no `cryptography` needed). |
| [passlib_bcrypt5_compat](./plugins/module_utils/passlib_bcrypt5_compat.py) | Compatibility helpers for using `passlib` 1.7.4 with `bcrypt` 5.x |
| [validate](./plugins/module_utils/validate.py)                             | Return a value or a default for empty values. |
| [versioned_deployment](./plugins/module_utils/versioned_deployment.py)     | Deployment engine of `bodsch.core.deploy_and_activate`. |
| [cache.cache_valid](./plugins/module_utils/cache/cache_valid.py)           | Check whether a cache file is older than a number of minutes. |
| [template.template](./plugins/module_utils/template/template.py)           | Render a Jinja2 template into a file (needs `jinja2`). |

### Filters

| Name                      | Description |
|:--------------------------|:----|
| [bodsch.core.clients_type](./plugins/filter/openvpn_persistent_pool.py)           | Select OpenVPN clients by type: `static` (default) or `roadrunner`. |
| [bodsch.core.compare_list](./plugins/filter/verify.py)                            | Return the items of the first list that are also in the second. |
| [bodsch.core.config_bool](./plugins/filter/types.py)                              | Turn a boolean into a string (`yes` / `no` by default). |
| [bodsch.core.directory_path](./plugins/filter/directory_path.py)                  | Turn a list of paths into a list of `{path: ...}` dicts. |
| [bodsch.core.dns_lookup](./plugins/filter/dns.py)                                 | Resolve a name (A and AAAA records) and return the result as a dictionary. Needs `dnspython`. |
| [bodsch.core.f2b_merge_jails](./plugins/filter/fail2ban_jails.py)                 | Merge two lists of Fail2Ban jail definitions by jail name. |
| [bodsch.core.fstypes](./plugins/filter/mount_fstypes.py)                          | List the `fstype` of every mount definition. |
| [bodsch.core.get_service](./plugins/filter/syslog_ng.py)                          | Find a service in the service facts by name prefix and return its name without `.service`. |
| [bodsch.core.hostname](./plugins/filter/inventory.py)                             | Return a host identifier string using a preference list over facts. |
| [bodsch.core.linked_version](./plugins/filter/linked_version.py)                  | Check whether a binary (`stat` result) is a link into the given install path. |
| [bodsch.core.log_directories](./plugins/filter/syslog_ng.py)                      | List the log directories used by syslog-ng log definitions. |
| [bodsch.core.merge_lists](./plugins/filter/sshd.py)                               | Merge a list of SSH host definitions into defaults by `host`; entries of the argument come first and replace defaults with the same `host`. |
| [bodsch.core.openvpn_clients](./plugins/filter/openvpn.py)                        | Append the `openvpn_mobile_clients` of a host to a list. |
| [bodsch.core.parse_checksum](./plugins/filter/parse_checksum.py)                  | Extract the checksum for a specific artifact from a list of checksum lines. |
| [bodsch.core.persistent_pool](./plugins/filter/openvpn_persistent_pool.py)        | List OpenVPN clients with a `static_ip` (name, state, static_ip). |
| [bodsch.core.python_extra_args](./plugins/filter/python.py)                       | Build the pip `extra_args` string from the piped list; adds `--break-system-packages` for Python 3.11 and newer. |
| [bodsch.core.remove_empty_values](./plugins/filter/clean_dictionary.py)           | Recursively remove `None`, empty strings, lists and dicts (keeps booleans and `0`). |
| [bodsch.core.sshd_values](./plugins/filter/sshd.py)                               | Rename snake_case keys to sshd_config keywords (`permit_root_login` → `PermitRootLogin`). |
| [bodsch.core.string_to_list](./plugins/filter/types.py)                           | Wrap a string or number in a list; lists are returned unchanged. |
| [bodsch.core.support_tls](./plugins/filter/support_tls.py)                        | True when `ssl` is enabled and CA, certificate and key files are set. |
| [bodsch.core.syslog_network_definition](./plugins/filter/syslog_ng.py)            | Render a syslog-ng network source or destination definition. |
| [bodsch.core.tls_directory](./plugins/filter/support_tls.py)                      | Return the common directory of the CA, certificate and key files; none if they are missing or in different directories. |
| [bodsch.core.type](./plugins/filter/types.py)                                     | Return the canonical Python type name (`str`, `int`, `dict`, ...). |
| [bodsch.core.union_by](./plugins/filter/union_by.py)                              | Combine a list of dictionaries with a list of defaults by a key. |
| [bodsch.core.upgrade](./plugins/filter/verify.py)                                 | Decide from two `stat` results whether an installed binary must be upgraded (true if the binary is a plain file, not a symlink). |
| [bodsch.core.verify_syslog_options](./plugins/filter/syslog_ng.py)                | Adapt syslog-ng global options to the syslog-ng version (`stats_freq` / `stats`). |

```yaml
- name: resolve a name with the system resolvers
  ansible.builtin.debug:
    msg: "{{ 'host.example.org' | bodsch.core.dns_lookup }}"

- name: resolve a name with a given resolver and timeout
  ansible.builtin.debug:
    msg: "{{ 'host.example.org' | bodsch.core.dns_lookup(timeout=5, dns_resolvers=['192.0.2.53']) }}"
```

### Lookups

| Name                      | Description |
|:--------------------------|:----|
| [bodsch.core.file_glob](./plugins/lookup/file_glob.py) | List files matching a pattern. |
| [bodsch.core.rbw](./plugins/lookup/rbw.py)             | Read secrets from Vaultwarden via the `rbw` CLI (needs `rbw` on the controller). |

### Actions

| Name                      | Description |
|:--------------------------|:----|
| [bodsch.core.deploy_and_activate](./plugins/action/deploy_and_activate.py) | Controller-side orchestration for deploying versioned binaries and activating them via symlinks. |


## Installing this collection

You can install the bodsch.core collection with the Ansible Galaxy CLI:

```bash
#> ansible-galaxy collection install bodsch.core
```

To install directly from GitHub:

```bash
#> ansible-galaxy collection install git@github.com:bodsch/ansible-collection-core.git
```


You can also include it in a `requirements.yml` file and install it with `ansible-galaxy collection install -r requirements.yml`, using the format:

```yaml
---
collections:
  - name: bodsch.core
    # version: ">=2.8.x"
```

The python module dependencies are not installed by `ansible-galaxy`.  They can
be manually installed using pip, see [Requirements & Dependencies](#requirements--dependencies).

## Using this collection


You can either call modules by their Fully Qualified Collection Name (FQCN), such as `bodsch.core.remove_ansible_backups`, 
or you can call modules by their short name if you list the `bodsch.core` collection in the playbook's `collections` keyword:

```yaml
- hosts: all
  collections:
    - bodsch.core
  tasks:
    - name: remove older ansible backup files
      remove_ansible_backups:
        path: /etc
```


## Examples

### `bodsch.core.aur`

```yaml
- name: install collabora package via aur
  become: true
  become_user: aur_builder
  bodsch.core.aur:
    state: present
    name: collabora-online-server
    repository: "{{ collabora_arch.source_repository }}"
  async: 3200
  poll: 10
  register: _collabora_installed
```

### `bodsch.core.yay`

```yaml
- name: install packages via yay
  become: true
  become_user: aur_builder
  bodsch.core.yay:
    state: present
    name:
      - visual-studio-code-bin
      - google-chrome

- name: keep packages up to date via yay
  become: true
  become_user: aur_builder
  bodsch.core.yay:
    state: latest
    name:
      - yay
```

### `bodsch.core.check_mode`

```yaml
- name: detect ansible check_mode
  bodsch.core.check_mode:
  register: _check_mode

- name: define check_mode
  ansible.builtin.set_fact:
    check_mode: '{{ _check_mode.check_mode }}'
```

### `bodsch.core.deploy_and_activate`

```yaml
- name: deploy and activate logstream_exporter version {{ logstream_exporter_version }}
  bodsch.core.deploy_and_activate:
    src_dir: "{{ logstream_exporter_local_tmp_directory }}"
    install_dir: "{{ logstream_exporter_install_path }}"
    link_dir: "/usr/bin"
    remote_src: false # "{{ 'true' if logstream_exporter_direct_download else 'false' }}"
    owner: "{{ logstream_exporter_system_user }}"
    group: "{{ logstream_exporter_system_group }}"
    mode: "0755"
    items:
      - name: "{{ logstream_exporter_release.binary }}"
        capability: "cap_net_raw+ep"
  notify:
    - restart logstream exporter
```

### `bodsch.core.easyrsa`

```yaml
- name: initialize easy-rsa - (this is going to take a long time)
  bodsch.core.easyrsa:
    pki_dir: '{{ openvpn_easyrsa.directory }}/pki'
    req_cn_ca: "{{ openvpn_certificate.req_cn_ca }}"
    req_cn_server: '{{ openvpn_certificate.req_cn_server }}'
    ca_keysize: 4096
    dh_keysize: "{{ openvpn_diffie_hellman_keysize }}"
    working_dir: '{{ openvpn_easyrsa.directory }}'
    force: true
  register: _easyrsa_result
```

### `bodsch.core.facts`

```yaml
- name: create custom facts
  bodsch.core.facts:
    state: present
    name: icinga2
    facts:
      version: "2.10"
      salt: fgmklsdfnjyxnvjksdfbkuser
      user: icinga2
```

### `bodsch.core.openvpn_client_certificate`

```yaml
- name: create or revoke client certificate
  bodsch.core.openvpn_client_certificate:
    clients:
      - name: molecule
        state: present
      - name: roadrunner_one
        state: absent
    working_dir: /etc/easy-rsa
```

### `bodsch.core.openvpn_crl`

```yaml
- name: Check CRL status and include revoked certificates
  bodsch.core.openvpn_crl:
    state: status
    pki_dir: /etc/easy-rsa/pki
    list_revoked_certificates: true

- name: Warn if CRL expires within 14 days
  bodsch.core.openvpn_crl:
    state: status
    pki_dir: /etc/easy-rsa/pki
    warn_for_expire: true
    expire_in_days: 14
  register: crl_status

- name: Regenerate (renew) CRL using Easy-RSA
  bodsch.core.openvpn_crl:
    state: renew
    pki_dir: /etc/easy-rsa/pki
    working_dir: /etc/easy-rsa
  register: crl_renew
```

### `bodsch.core.openvpn_ovpn`

```yaml
- name: Force recreation of an existing .ovpn file
  bodsch.core.openvpn_ovpn:
    state: present
    username: carol
    destination_directory: /etc/openvpn/clients
    force: true
```

### `bodsch.core.openvpn_version`

```yaml
- name: Get OpenVPN version
  bodsch.core.openvpn_version:
  register: openvpn

- name: Print parsed version
  ansible.builtin.debug:
    msg: "OpenVPN version: {{ openvpn.version }}"
```

### `bodsch.core.openvpn`

```yaml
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
    secret: /dev/null              # required by module interface, not used here
    username: alice
    destination_directory: /etc/openvpn/clients
    chdir: /etc/easy-rsa

- name: Create user only if marker does not exist
  bodsch.core.openvpn:
    state: create_user
    secret: /dev/null
    username: bob
    destination_directory: /etc/openvpn/clients
    chdir: /etc/easy-rsa
    creates: /var/lib/openvpn/clients/bob.created
```

### `bodsch.core.package_version`

```yaml
- name: get version of available package
  bodsch.core.package_version:
    package_name: nano
  register: package_version
```

### `bodsch.core.pip_requirements`

```yaml
- name: create pip requirements file
  bodsch.core.pip_requirements:
    name: docker
    state: present
    requirements:
      - name: docker
        compare_direction: "=="
        version: 6.0.0

      - name: setuptools
        version: 39.1.0

      - name: requests
        versions:
          - ">= 2.28.0"
          - "< 2.30.0"
          - "!= 2.29.0"
  register: pip_requirements
```

### `bodsch.core.remove_ansible_backups`

```yaml
- name: remove older ansible backup files
  bodsch.core.remove_ansible_backups:
    path: /etc
    hold: 4
```

### `bodsch.core.sync_directory`

```yaml
- name: syncronize config for first run
  bodsch.core.sync_directory:
    source_directory: "{{ nextcloud_install_base_directory }}/nextcloud/{{ nextcloud_version }}/config_DIST"
    destination_directory: "{{ nextcloud_install_base_directory }}/nextcloud/config"
    arguments:
      verbose: true
      purge: false
```

### `bodsch.core.syslog_cmd`

```yaml
- name: detect config version
  bodsch.core.syslog_cmd:
    parameters:
      - --version
  when:
    - not running_in_check_mode
  register: _syslog_config_version

- name: validate syslog-ng config
  bodsch.core.syslog_cmd:
    parameters:
      - --syntax-only
  check_mode: true
```


### `bodsch.core.bash_aliases`

```yaml
- name: Manage bash aliases/functions for many users in one task
  become: true
  bodsch.core.bash_aliases:
    state: present
    backup: true
    fail_on_error: true
    common_aliases:
      - alias: ll
        command: "ls -lah"
    users:
      - name: alice
        aliases:
          - alias: foo
            command: "echo 'foo'"
        functions:
          - name: mkcd
            content: |
              mkdir -p "$1" && cd "$1"
      - name: bob
        manage_bashrc: true
        aliases: []
        functions: []
```

### `bodsch.core.find_files`

```yaml
- name: Collect file information for multiple paths
  bodsch.core.find_files:
    file_list:
      - /etc/passwd
      - /etc/shadow
      - /does/not/exist

- name: Use SHA-512 for checksums
  bodsch.core.find_files:
    names:
      - /etc/hosts
      - /etc/resolv.conf
    get_checksum: true
    checksum_algorithm: sha512
```



### `atomic_file` (module util)

```python
from ansible_collections.bodsch.core.plugins.module_utils.atomic_file import AtomicFileWriter

# The data goes to a temporary file in the same directory, which then replaces
# the destination. An existing file keeps its mode; a new one gets 0666 minus umask.
# On an error the destination is left untouched and the temporary file is removed.
try:
    with AtomicFileWriter(destination=data_file, mode="w", encoding="utf-8") as file_handle:
        file_handle.write(data)
except OSError as exc:
    self.module.fail_json(msg=f"Atomic file write failed: {exc}")
```

### `bodsch.core.directories`

```yaml
- name: Create custom directory tree
  bodsch.core.directories:
    base_path: /srv/app
    owner: appuser
    group: appgroup
    mode: "0775"
    paths:
      - path: data/cache          # → /srv/app/data/cache  (global owner/group/mode)
        owner: cacheuser          # owner override
        mode: "0770"
      - path: /opt/shared         # → /opt/shared          (absolute, global defaults)
      - path: tmp                 # → /srv/app/tmp
        mode: "0700"
      - path: /var/log/myapp      # → /var/log/myapp
        owner: syslog
        group: adm
        mode: "0750"

- name: create vaultwarden custom directory tree
  when:
    - not running_in_check_mode
  bodsch.core.directories:
    owner: vaultwarden
    group: vaultwarden
    mode: "0775"
    base_path: "{{ vaultwarden_config.directories.data }}"
    paths:
      - path: icon_cache
      - path: attachments
      - path: sends
      - path: tmp
      - path: templates
```

## Testing

Sanity and unit tests for the plugins are described in [tests/README.md](./tests/README.md).
The roles are tested with molecule.

## Contribution

Please read [Contribution](CONTRIBUTING.md)

## Development,  Branches (Git Tags)

The `main` Branch is my *Working Horse* includes the "latest, hot shit" and can be complete broken!

If you want to use something stable, please use a [Tagged Version](https://github.com/bodsch/ansible-collection-core/tags)!


## Author

- Bodo Schulz

## License

[Apache](LICENSE)

**FREE SOFTWARE, HELL YEAH!**
