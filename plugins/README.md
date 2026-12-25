# Collections Plugins Directory

## modules

All modules, filters and lookups are listed in the [collection README](../README.md#included-content).
Their full documentation (options, examples, return values) is shown by `ansible-doc`:

```bash
ansible-doc --type module bodsch.core.remove_ansible_backups
ansible-doc --type lookup bodsch.core.file_glob
```

## module_utils

Shared Python code for modules, also used by other `bodsch.*` collections.

### `checksum`

```python
from ansible_collections.bodsch.core.plugins.module_utils.checksum import Checksum

c = Checksum(module)

print(c.checksum("fooo"))                       # sha256 hex digest of a string, dict or list
print(c.checksum_from_file("/etc/fstab"))      # None if the file does not exist

# compare data with the checksum stored in a file
changed, new_checksum, old_checksum = c.validate("/var/cache/app/config.checksum", data)
changed, new_checksum, old_checksum = c.validate_from_file("/var/cache/app/config.checksum", "/etc/app.conf")
c.write_checksum("/var/cache/app/config.checksum", new_checksum)
```

### `file`

```python
from ansible_collections.bodsch.core.plugins.module_utils.file import remove_file, create_link, chmod
```

- `create_link(source, destination, force=False)`
- `remove_file(file_name)`
- `chmod(file_name, mode)`

### `directory`

```python
from ansible_collections.bodsch.core.plugins.module_utils.directory import create_directory
```

- `create_directory(directory, owner=None, group=None, mode=None)`
- `create_directory_tree(directory_tree, current_state)`
- `permstr_to_octal(modestr, umask)`
- `current_state(directory)`
- `fix_ownership(directory, force_owner=None, force_group=None, force_mode=False)`

### `atomic_file`

```python
from ansible_collections.bodsch.core.plugins.module_utils.atomic_file import AtomicFileWriter

with AtomicFileWriter(destination="/etc/app.conf", mode="w", encoding="utf-8") as fh:
    fh.write(data)
```

The data goes to a temporary file in the same directory, which then replaces the destination.
An existing file keeps its mode; a new one gets 0666 minus umask. On an error the destination
is left untouched and the temporary file is removed.

### `cache`

```python
from ansible_collections.bodsch.core.plugins.module_utils.cache.cache_valid import cache_valid
```

- `cache_valid(module, cache_file_name, cache_minutes=60, cache_file_remove=True)`

### `template`

```python
from ansible_collections.bodsch.core.plugins.module_utils.template.template import write_template
```

- `write_template(file_name, template, data)`: renders the Jinja2 string `template` with
  `item=data` into `file_name`. Raises `RuntimeError` (and writes nothing) if `jinja2` is not
  installed on the managed node.

### `dns_lookup`

```python
from ansible_collections.bodsch.core.plugins.module_utils.dns_lookup import dns_lookup
```

- `dns_lookup(dns_name, timeout=3, dns_resolvers=None)`: A and AAAA records; without
  `dns_resolvers` the system resolvers are used. Needs `dnspython`.

### `crypto_utils`

Certificate and CRL helpers modelled on `community.crypto` (`get_crl_info`,
`get_relative_time_option`, `CertificateInfoRetrieval`). Needs `cryptography`.

## lookup

### `file_glob`

```yaml
- name: Display paths of all .tpl files
  ansible.builtin.debug:
    msg: "{{ lookup('bodsch.core.file_glob', '.tpl') }}"
```

### `rbw`

```yaml
- name: Read a password from Vaultwarden by UUID
  ansible.builtin.debug:
    msg: "{{ lookup('bodsch.core.rbw', '0123-uuid-4567', field='password') }}"
```

## filter

### `types`

- `type()`
- `config_bool(data, true_as="yes", false_as="no")`
- `string_to_list()`

### `verify`

- `compare_list(data_list, compare_to_list)`
- `upgrade(install_path, bin_path)`

### `dns`

- `dns_lookup(timeout=3, dns_resolvers=None)`: A and AAAA records; without `dns_resolvers` the system resolvers are used, e.g. `'host.example.org' | bodsch.core.dns_lookup(dns_resolvers=['192.0.2.53'])`

### `python`

- `python_extra_args(python_version=ansible_python.version, extra_args=[], break_system_packages=True)`, e.g. `my_pip_args | default([]) | bodsch.core.python_extra_args(python_version=ansible_python.version)`. The piped list and `extra_args` are joined in this order, duplicates removed.

### `union_by`

- `union_by(defaults, union_by='name')`, e.g. `docker_python_packages | bodsch.core.union_by(docker_defaults_python_packages, union_by='name')`
- Both arguments are lists of dicts. The defaults keep their order; an entry with the same `union_by` value replaces the default completely; other entries are appended.

### `parse_checksum`

- `parse_checksum('nginx-prometheus-exporter', ansible_facts.system, system_architecture)`

## misc

This directory can be used to ship various plugins inside an Ansible collection. Each plugin is placed in a folder that
is named after the type of plugin it is in. It can also include the `module_utils` and `modules` directory that
would contain module utils and modules respectively.

Here is an example directory of the majority of plugins currently supported by Ansible:

```bash
└── plugins
    ├── action
    ├── become
    ├── cache
    ├── callback
    ├── cliconf
    ├── connection
    ├── filter
    ├── httpapi
    ├── inventory
    ├── lookup
    ├── module_utils
    ├── modules
    ├── netconf
    ├── shell
    ├── strategy
    ├── terminal
    ├── test
    └── vars
```

A full list of plugin types can be found at [Working With Plugins](https://docs.ansible.com/ansible-core/devel/plugins/plugins.html).
