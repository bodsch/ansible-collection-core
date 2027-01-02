# Tests for bodsch.core

| What | Where | Runs on |
|---|---|---|
| Unit tests of the Python plugins | `tests/unit/` | pytest or `ansible-test units` |
| Sanity | `tests/sanity/ignore-<core>.txt` | `ansible-test sanity` |
| Role tests | `roles/<role>/molecule/` | molecule (via tox, see the Makefile) |

## Unit tests

Collection-wide checks (each plugin is one parametrized test case):

| File | Checks |
|---|---|
| `plugins/modules/test_docs_contract.py` | DOCUMENTATION/EXAMPLES/RETURN exist and parse; options match the real `argument_spec` (type, required, default, choices, elements, aliases, suboptions); EXAMPLES use the FQCN and only existing options. |
| `plugins/test_optional_imports.py` | Every plugin imports when optional libraries (jinja2, cryptography, dnspython, dirsync, apt, MySQL drivers, ...) are missing. Target-side plugins may not rely on jinja2 or cryptography; controller-side plugins may, as ansible-core ships them. |
| `plugins/test_python_compat.py` | Syntax and stdlib usage work on the oldest supported Python (3.10: Debian 12 / Ubuntu 22.04 on the managed node, ansible-core >= 2.17 on the controller). |
| `plugins/filter/test_filter_loading.py` | Filter files load, export callables, no filter name is defined twice; `plugins/filter/<name>.yml` docs parse and name an existing filter. |
| `plugins/lookup/test_lookup_loading.py` | Lookups provide a `LookupModule` and a DOCUMENTATION with the right name. |
| `plugins/test_shebangs.py` | Modules have no shebang or exactly `#!/usr/bin/python` (only that one honours `ansible_python_interpreter`); all other plugins have none. No plugin file is executable. |
| `plugins/action/test_deploy_and_activate.py` | Action plugin with a faked remote: an unquoted YAML `mode` reaches the worker as octal string; `install_dir` is created by the worker (so it cleans up after its own failure); on an exception only an `install_dir` created in this run is removed. |
| `plugins/filter/test_filter_docs.py` | Every exported filter has ansible-doc documentation (sidecar `<name>.yml` or inline `DOCUMENTATION`); documented options equal the function parameters, `required` exactly when the parameter has no default. |
| `roles/test_argument_specs.py` | `meta/argument_specs.yml` of every role documents exactly the variables of `defaults/main.yml`, documented defaults match, and the defaults pass the validation. |
| `plugins/test_version_added.py` | `version_added` of every plugin, option and suboption is a major or minor release (`X.Y.0`), as sanity requires. |
| `plugins/modules/test_argspec_validation.py` | What the argument specs accept, convert, reject or warn about, run through ansible-core's own `ArgumentSpecValidator` (bash_aliases `users`, sync_directory `arguments`, openvpn_client_certificate `clients`, path options, syslog_cmd `parameters`, the deprecated package_version option). |

For action plugins, the documentation lives in a doc-only file `plugins/modules/<name>.py`
(for example `deploy_and_activate`). `test_docs_contract.py` compares its options with the
arguments the action plugin reads (`args.get("x")` / `args["x"]`).

Tests for single plugins:

| File | Checks |
|---|---|
| `plugins/modules/test_pip_requirements.py` | `pip_requirements`: file format, idempotency, restore of a deleted file, file modes (new 0644, existing kept), atomic write on failure, `state=absent` (with and without `requirements`), works without jinja2.; unsafe names rejected. Check mode (present/absent); invalid `compare_direction` / `versions` entries fail. |
| `plugins/modules/test_remove_ansible_backups.py` | `remove_ansible_backups` through `main()` on real files: keeps the newest per file, files with the same prefix (`nginx.conf` / `nginx.service`) are separate groups, newest by timestamp not by pid, backups without pid count, `hold=0` and check mode, other files ignored, negative `hold` rejected, missing path. A backup that cannot be removed is reported, the others are removed. `removed` is always a dict; `verbose` is deprecated. |
| `plugins/modules/test_sync_directory.py` | `sync_directory` fails with an install hint when `dirsync` is missing. With the real `dirsync` (skipped where it is not installed): sync then unchanged, updated and purged files count as changed, include/exclude patterns, `create` for a missing destination, destination modes are kept (no `force` chmod), copy errors fail. Check mode predicts copies, updates and purges with the include/exclude rules. |
| `plugins/modules/test_syslog_cmd.py` | `syslog_cmd` through `main()` with faked `syslog-ng`: version (3.38, 4.8), syntax ok, syntax error fails with `msg`, `--syntax-only` / `--version` also run in check mode, other parameters rejected, split parameters, not installed. |
| `plugins/modules/test_yay.py` | `yay` through `main()` with faked pacman/yay (real output formats): present installs only missing, provided names (`sh` by `bash`) count as installed, latest upgrades only requested packages, absent / not installed, install error with `msg`, root rejected before yay runs. Package groups count as installed when all members are. `absent` removes without `--cascade`. The sync databases are never refreshed (no `--refresh`, `-Sy`, `--sysupgrade`). |
| `plugins/modules/test_account_defaults.py` | `account_defaults` end to end against the local passwd/group database: explicit user, fallback to `default_user`, explicit group, missing user (fails by default, `null` uid/gid with `fail_on_missing_user=false`), check mode. |
| `plugins/modules/test_apt_sources.py` | `apt_sources` through `main()` with the repo file in a temp dir: without `key`, `signed_by`, check mode, `state=absent` (also in check mode), invalid filename, invalid spec fails before a key is fetched. Key handling: `module_utils/test_deb822_repo.py`. `update_cache`: runs once, a failed update restores the previous repo file and is retried on the next run, missing `apt-get` reported, `state=absent` updates too. `dpkg-query -S` diversion lines are skipped; `.asc` keyrings inside a `.deb` are found (`.gpg` preferred). Missing tools are reported via `get_bin_path`. |
| `plugins/modules/test_aur.py` | `aur`: install from a repository (clone, `git pull` of an existing checkout, `makepkg` arguments), version comparison (same version, pkgrel bump, epoch, upstream without pkgrel), `git clone` error keeps stderr, removal, AUR tarball fallback (install, unchanged run, path traversal blocked, unknown package). Installed VCS packages (`pkgver()`) are not rebuilt. `absent` removes without `--cascade`. |
| `plugins/modules/test_bash_aliases.py` | `bash_aliases` in a temp home (only `pwd.getpwnam` faked): rendering, second run unchanged, rendered files sourced by a real `bash`, block appended to an existing `.bashrc` keeps its mode, multi-line comments, check mode, backup, `state=absent` (also in check mode), unknown user does not stop the others, `fail_on_error=false`, invalid input. Heredocs in functions work, a symlinked `.bashrc` stays a symlink, a wrong group is corrected. |
| `plugins/modules/test_check_mode.py` | `check_mode` reports the effective check mode through `main()`; parameters are rejected. |
| `plugins/modules/test_deploy_and_activate_remote.py` | `deploy_and_activate_remote` through `main()`: deploy into temp dirs (mode, symlink), second run unchanged, check mode returns the plan, `items` required. Logic: `module_utils/test_versioned_deployment.py`. Unquoted YAML `mode` (int) is applied as mode. |
| `plugins/modules/test_openvpn_crl.py` | `openvpn_crl`: `state=status` needs `cryptography` and says so; `renew` works without it; status of real CRLs (expiry threshold, revoked certificates), a CRL without `next_update` never expires, a missing CRL is named; `renew` replaces the CRL and keeps the old one when Easy-RSA fails. `renew` only when due (`renew_before_days`, `force`), creates a missing CRL. |
| `plugins/modules/test_directories.py` | `directories`: `~` and environment variables in `base_path` and `paths[].path` are expanded (argspec `type=path`), second run unchanged; check mode compares the real state (unchanged / mode change predicted / new directory), mode correction and per-path override, unquoted YAML octal modes, invalid mode/owner, file in the way. Symbolic modes (`u=rwx,g=rx,o=`, `g+w`), also for new directories and in check mode. |
| `plugins/modules/test_easyrsa_module.py` | `easyrsa` through `main()` with `run_command` faked per step: full run then unchanged, default key sizes (CA 4096, DH 2048), explicit sizes, stop at the first failed step, `req_cn_server` required, a new CA needs `req_cn_ca` (an existing one does not), `force` rebuilds the PKI. Named `_module` because `module_utils/test_easyrsa.py` exists (pytest needs unique basenames). Check mode predicts the missing steps (also with `force`, and fails without `req_cn_ca`). |
| `plugins/modules/test_facts.py` | `facts` with facts.d and the cache in a temp dir; the `.fact` file is run with a real `bash`: write then unchanged, shell syntax (`$VAR`, `$(cmd)`, backticks, backslashes) in values stays verbatim, an old-format fact file is rewritten, append/replace, check mode, `state=absent`, invalid names. `.fact` file and `facts.d` get 0755; a failed write keeps the old `.fact` file. `facts` is not needed for `state=absent`. |
| `plugins/modules/test_find_files.py` | `find_files` through `main()` on real files: existing/missing, `follow` on a symlink, checksum only for regular files (algorithm alias), an unreadable path carries `error`, invalid algorithm rejected. `isreg` / `isdir` / `islnk`. |
| `plugins/modules/test_openvpn_module.py` | `openvpn`: each state needs only its own binary (`genkey`: openvpn, `create_user`: easyrsa), `secret` not needed for `create_user`, required options per state. Certificate inlining and genkey syntax: `test_openvpn_certificates.py`. `genkey` keeps an existing key, `force` regenerates. `genkey` syntax follows the OpenVPN version, `template` option, `easyrsa_directory` and `create_user` deprecated. |
| `plugins/modules/test_openvpn_client_certificate.py` | `openvpn_client_certificate` with a temp PKI and HOME, easyrsa faked like 3.2: create then unchanged, changed key reported, revoke then unchanged, `force` recreates, unsafe names (`..`, `/`) rejected without touching the home directory, invalid entries do not stop the others, `msg` names the failed clients. |
| `plugins/modules/test_openvpn_ovpn.py` | `openvpn_ovpn` through `main()` with a temp PKI and template: works without openvpn/easyrsa installed, second run unchanged, the `.ovpn` is created with 0600 (never readable by others), `state=absent` then unchanged, `absent` also removes the `creates` marker, `force` rewrites, missing key reported, unsafe usernames rejected. A renewed certificate, a changed template or manual edits rewrite the file. `template` option, missing template reported. |
| `plugins/modules/test_openvpn_version.py` | `openvpn_version` through `main()` with real `openvpn --version` first lines (2.7.10, 2.6.3): version parsed, unparsable output fails with `msg`, runs in check mode. Pre-releases and git builds (`2.7_rc2`, `2.6_git`). |
| `plugins/modules/test_package_version.py` | `package_version` through `main()`: apt (python3-apt faked) version formats incl. native versions and two-digit epochs, `state=installed` uses the installed version, not installed / unknown package, missing python3-apt; pacman with real outputs (epoch, regex characters in the name, only similar names found, `--query` for installed); unsupported distribution. apt: `state=installed` does not refresh the lists, a failed refresh uses the existing lists with a warning. Check mode reads without refreshing; Debian/Arch derivatives via `ID_LIKE`. |
| `plugins/modules/test_openvpn_certificates.py` | `openvpn` (`create_user`) and `openvpn_ovpn` (`present`): broken or missing client certificate ends in `fail_json` with the file name and writes nothing; a valid certificate is inlined; `genkey` command per distribution. |
| `plugins/module_utils/test_deb822_repo.py` | `Deb822RepoSpec` render/validate, `validate_filename`; repo file create/unchanged/check mode, mode drift reported; key `download` (unchanged run, mode drift, checksum mismatch, HTTP error, remove); key `deb` (install, unchanged run, check mode on first run and when up to date). |
| `plugins/module_utils/test_diff.py` | `SideBySide`: line numbers and `-`/`+` placeholders, dict input as JSON, rows stay aligned when only one side wraps, width, titles, `diff_between_files`. |
| `plugins/module_utils/test_directory.py` | `directory`: `create_directory` (modes as string or int, owner or group alone, root as owner), `fix_ownership` (defaults change nothing, invalid mode is reported, no `print`), `create_directory_tree`. Only `os.chown` is faked. |
| `plugins/module_utils/test_passlib_bcrypt5_compat.py` | `_major_version`; bcrypt wrappers cut to 72 bytes, applied once, only for passlib 1.x with bcrypt >= 5; end to end with the real libraries when passlib 1.x and bcrypt >= 5 are installed (skipped otherwise). |
| `plugins/module_utils/test_pem.py` | `pem`: certificate blocks in order, text around them ignored, malformed blocks raise `ValueError`, `first_certificate()` names the file. |
| `plugins/module_utils/test_atomic_file.py` | `AtomicFileWriter` (also used by bodsch.systemd): staging in the destination directory, modes, symlinks, umask, cleanup after exceptions, fsync and replace failures. |
| `plugins/module_utils/test_checksum.py` | `Checksum`: str/dict/list hashing, `validate` round trip, `validate(..., None)` removes the checksum file, empty checksum files, `validate_from_file`, `write_checksum`. |
| `plugins/module_utils/test_crypto_utils.py` | `crypto_utils`: imports and time helpers without `cryptography`, clear errors when parsing needs it, CRL and certificate info, no deprecated time API, public key fingerprints. |
| `plugins/module_utils/test_dns_lookup.py` | `dns_lookup`: IPv4/IPv6 results, NXDOMAIN and other DNS errors as error results, explicit and system resolvers, behaviour without `dnspython`. Only the resolver transport is faked, with dnspython's own exceptions. |
| `plugins/module_utils/test_easyrsa.py` | `EasyRSA`: full run and second run in a custom PKI directory (fake easyrsa writes into the PKI like the real one), rc 3 with output on failure, command lines (server request with the server CN), default `ca_keysize` 4096, default PKI without `pki_dir`; `openvpn_crl` renew uses its `pki_dir`. |
| `plugins/module_utils/test_small_utils.py` | `lists` (`compare_two_lists` incl. debug messages, `find_in_list`), `file` (`create_link` with and without `force`, `remove_file`, `chmod`), `cache_valid`, `module_results.results`, `validate`. |
| `plugins/module_utils/test_versioned_deployment.py` | `BinaryDeploy`: copy, mode and links, second run unchanged, check mode plan, setuid survives an ownership change, `cleanup_on_failure` removes only an install dir created by the run, missing source; capability normalisation and `getcap` parsing. Missing getcap/setcap fail with the install hint. |
| `plugins/module_utils/test_template.py` | `template`: imports without jinja2, clear error and no file written without it, rendering with it. |
| `plugins/filter/test_sshd.py` | `merge_lists`: user Host blocks first, remaining defaults after, arguments not changed, empty input (`{}` is the sshd role default), `AnsibleFilterError` for entries without `host`; `sshd_values` key mapping. |
| `plugins/filter/test_fail2ban_jails.py` | `f2b_merge_jails`: shallow merge by `name`, new jails added, sorted, duplicate names, inputs not changed, `AnsibleFilterError` for invalid input. |
| `plugins/filter/test_misc_filters.py` | `linked_version` (positional and keyword call, `version` optional), `directory_path`, `hostname` (preference order, any mapping). |
| `plugins/filter/test_parse_checksum.py` | `parse_checksum` with promu and goreleaser checksum files: the documented call without extension, the architecture is not a prefix match (`amd64` vs `amd64v3`), the OS is case-insensitive, the application starts the file name. |
| `plugins/filter/test_small_filters.py` | `remove_empty_values` (false and 0 kept, nested, values that become empty kept, input unchanged); `persistent_pool` and `clients_type`. |
| `plugins/filter/test_mount_fstypes.py` | `fstypes`: fstype list in order, `None` as empty, missing `fstype` names mountpoint and source, `AnsibleFilterError` for invalid input. |
| `plugins/filter/test_support_tls.py` | `support_tls` / `tls_directory`: complete and incomplete `ssl` sections, files in different directories, invalid input (same contract as in bodsch.certs). |
| `plugins/filter/test_openvpn_clients.py` | `openvpn_clients`: mobile clients of a host appended, input list not changed, hosts without clients, empty start. |
| `plugins/filter/test_python.py` | `python_extra_args`: piped list kept, order kept and duplicates removed, `--break-system-packages` from 3.11, arguments not changed, `AnsibleFilterError` for invalid input. |
| `plugins/filter/test_syslog_ng.py` | `syslog_network_definition`: keys before `ip` kept, `ip` first (positional host in destinations), value types, nested dicts; `verify_syslog_options`: `stats_freq` → `stats.freq` from 4.1, `stats` removed below, input not changed; `get_service`, `log_directories`. |
| `plugins/filter/test_types.py` | `config_bool`: booleans become `true_as`/`false_as`, other values pass through unchanged; `string_to_list` (booleans give `[]`). |
| `plugins/filter/test_union_by.py` | `union_by`: defaults kept in order, replace by key, new entries appended, arguments not changed, `AnsibleFilterError` for invalid input and duplicate keys. |
| `plugins/filter/test_verify.py` | `compare_list`; `upgrade` with all stat combinations and with failed/skipped stat results, and with only the binary's stat result. |
| `plugins/filter/test_dns.py` | `dns_lookup` filter: `AnsibleFilterError` naming the filter (missing `dnspython`, invalid input), system resolvers by default, timeout strings. |

Only plugin files committed to git are tested (`git ls-files`), so a local run sees
the same files as CI; uncommitted work in progress is left out. Files ending in
`save`/`obsolate` and the `plugins/modules/obsolete/` directory are never tested.
Outside a git checkout every file counts.

`tests/unit/helpers.py` holds the shared pieces: argument_spec capture, doc parsing,
`blocked_imports()`, `action_doc_module()` / `action_arguments()` for action plugins, a
`FakeModule` for testing a module's `run()` without Ansible, and `deprecations()`.
`FakeModule(missing_bins=...)` treats programs as not installed the way the real
`AnsibleModule` does: `get_bin_path(required=True)` fails, and `run_command` fails the
module with `[Errno 2]` (it never returns rc 127).

### Known issues

Drift that is known but not fixed yet is listed in a `KNOWN_ISSUES` dict at the top of
each test file and marked `xfail(strict=True)`. When a plugin gets fixed, its test
passes unexpectedly and **fails** the run: remove the entry then. Do not add entries
for new code: fix the code.

Currently listed: none.

### CI

`.github/workflows/plugins.yml`:

| Job | ansible-core / Python | What |
|---|---|---|
| sanity | 2.17 / 3.10, 2.18 / 3.11, latest / 3.13 | `ansible-test sanity` on `plugins/` and `tests/unit/` |
| units | 2.17 / 3.10, 2.18 / 3.11, latest / 3.12 and 3.13 | `ansible-test units` (with `dnspython` and `dirsync` installed; jinja2 and cryptography come with ansible-core) |

2.17 with Python 3.10 is the oldest supported combination (Ubuntu 22.04, `requires_ansible: '>=2.17'`),
3.11 is the Python of Debian 12. The roles have their own workflows (molecule).

The sanity job runs with `continue-on-error: true` until the existing findings are fixed;
it shows the results but does not fail the workflow. The unit tests do.

### Running

`ansible-test` needs the collection at `.../ansible_collections/bodsch/core/`:

```sh
ansible-test units --local --python 3.12
```

For a quick pytest run from any checkout, link it into a scratch tree first:

```sh
mkdir -p /tmp/ac/ansible_collections/bodsch
ln -sfn "$PWD" /tmp/ac/ansible_collections/bodsch/core
cd /tmp/ac/ansible_collections/bodsch/core
PYTHONPATH="/tmp/ac:$HOME/.ansible/collections" python -m pytest tests/unit -q
```

`tests/unit/conftest.py` stops the run if `ansible_collections.bodsch.core` would be
imported from somewhere else (e.g. an installed copy in `~/.ansible/collections`).

## Sanity ignores

`tests/sanity/ignore-<ansible-core version>.txt`, one file per core version tested in
`.github/workflows/plugins.yml` (currently 2.17, 2.18 and 2.22 as "latest"); keep them identical
unless a rule only exists in some versions. A new ansible-core release needs a new file.
They only hold rules that apply to modules shipped in the Ansible community package,
not to this collection:

- `validate-modules:missing-gplv3-license`: the collection is Apache-2.0.
- `validate-modules:import-before-documentation`: a style rule of ansible/ansible.

Every other sanity finding is a defect to fix, not to ignore.

## Manual tests

`tests/test_lookup.yml` is a playbook for the `bodsch.core.rbw` lookup. It needs a working
`rbw` (Bitwarden / Vaultwarden) login on the controller and the entry IDs of your own vault, so
it does not run in CI:

```sh
ansible-playbook tests/test_lookup.yml
```
