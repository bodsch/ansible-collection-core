# Ansible Role: `bodsch.core.pacman`

Ansible role to configure pacman.

## Requirements

The role works on ArchLinux and Artix Linux only; on other systems it stops with an error.

There are pre-defined values for [Arch Linux](vars/archlinux.yml) and [Artix Linux](vars/artixlinux.yml).

## Role Variables

```yaml
pacman_config: {}
#   architecture: auto
#   color: true
#   verbose_pkg_lists: true
#   parallel_downloads: 2
#   no_progress_bar: false

pacman_options: {}
#   no_extract:
#     - "usr/share/help/* !usr/share/help/en*"
#     - "usr/share/gtk-doc/html/*"
#     - "usr/share/doc/*"
#     - "usr/share/man/*"
#     - "usr/share/info/*"
#     - "usr/share/vim/vim*/lang/*"

pacman_repositories: {}
#   custom:
#     enabled: false
#     sig_level:
#       - Optional
#       - TrustAll
#     server: file:///home/custompkgs
#     usage:
#       - All
#
#   core:
#     enabled: true
#     include: /etc/pacman.d/mirrorlist

pacman_mirrors: {}
#   "Default mirrors":
#     enabled: true
#     servers:
#       - https://geo.mirror.pkgbuild.com/$repo/os/$arch
#       - https://mirror.rackspace.com/archlinux/$repo/os/$arch
#       - https://mirror.leaseweb.net/archlinux/$repo/os/$arch

# primary useable for Artix
pacman_custom_mirrors: []
#   - file: /etc/pacman.d/mirrorlist-universe
#     "universe":
#       enabled: true
#       servers:
#         - https://universe.artixlinux.org/$arch
#         - https://mirror1.artixlinux.org/universe/$arch
#         - https://mirror.pascalpuffke.de/artix-universe/$arch
#         - https://artixlinux.qontinuum.space/artixlinux/universe/os/$arch
#         - https://mirror1.cl.netactuate.com/artix/universe/$arch
#         - https://ftp.crifo.org/artix-universe/

pacman_hooks: []
#   - name: linux-modules-post
#     trigger:
#       operations:
#         - Upgrade
#       type: Package
#       targets:
#         - linux
#     action:
#       description: "Restore Linux kernel modules"
#       when: PostTransaction
#       depends:
#         - coreutils
#         - rsync
#       exec:
#         - /bin/sh -xc 'KVER="${KVER:-$(uname -r)}"; if test -e "/lib/modules/backup/${KVER}"; then rsync -AHXal --ignore-existing "/lib/modules/backup/${KVER}" /lib/modules/; fi; rm -rf /lib/modules/backup'
```

`pacman_config`, `pacman_repositories`, `pacman_mirrors` and `pacman_options` are merged
recursively into the role defaults (`pacman_defaults_*` in `vars/`).

### `pacman_config`

[documentation](https://archlinux.org/pacman/pacman.conf.5.html#_options)

Settings of the `[options]` section of `/etc/pacman.conf`. Merged recursively into
`pacman_defaults_config` (`vars/main.yml`); the role defaults also set `download_user: alpm`
and `disable_sandbox: false`.

```yaml
pacman_config:
  root_dir: "/"
  db_path: /var/lib/pacman/
  cache_dir: /var/cache/pacman/pkg/
  log_file: /var/log/pacman.log
  gpg_dir: /etc/pacman.d/gnupg/
  hook_dir: /etc/pacman.d/hooks/
  hold_pkg:
    - pacman
    - glibc
  xfer_command: /usr/bin/curl -s -L -C - -f -o %o %u
  clean_method: KeepInstalled
  architecture: auto
  ignore_pkg: []
  ignore_group: []
  no_upgrade: []
  no_extract: []

  use_syslog: true
  color: true
  no_progress_bar: true
  check_space: true
  verbose_pkg_lists: false
  parallel_downloads: 5

  sig_level:
    - Required
    - DatabaseOptional
  local_file_sig_level:
    - Optional
  remote_file_sig_level:
    - Required
```

### `pacman_options`

Only `no_extract` is used: each entry is written as its own `NoExtract` line in an additional
`[options]` section at the end of `/etc/pacman.conf`.

```yaml
pacman_options:
  no_extract:
    - "usr/share/help/* !usr/share/help/en*"
    - "usr/share/gtk-doc/html/* usr/share/doc/*"
    - "usr/share/locale/* usr/share/X11/locale/* usr/share/i18n/*"
    - "!*locale*/en*/* !usr/share/i18n/charmaps/UTF-8.gz !usr/share/*locale*/locale.*"
    - "!usr/share/*locales/en_?? !usr/share/*locales/i18n* !usr/share/*locales/iso*"
    - "!usr/share/*locales/trans*"
    - "usr/share/man/* usr/share/info/*"
    - "usr/share/vim/vim*/lang/*"
```

### `pacman_repositories`

[documentation](https://archlinux.org/pacman/pacman.conf.5.html#_repository_sections)

[Package and Database Signature Checking](https://archlinux.org/pacman/pacman.conf.5.html#_package_and_database_signature_checking_a_id_sc_a)

[Artix Support](https://wiki.artixlinux.org/Main/Repositories)

[cleaning old repositories](https://archlinux.org/news/cleaning-up-old-repositories/)


```yaml
pacman_repositories:
  custom:
    enabled: false
    sig_level:
      - Optional
      - TrustAll
    server: file:///home/custompkgs
    usage:
      - All

  core:
    enabled: true
    include: /etc/pacman.d/mirrorlist

  extra:
    enabled: true
    include: /etc/pacman.d/mirrorlist

  community-testing:
    enabled: false
    include: /etc/pacman.d/mirrorlist

  community:
    enabled: false
    include: /etc/pacman.d/mirrorlist
```

### `pacman_mirrors`

Written to `/etc/pacman.d/mirrorlist` (only when not empty). Each key is a comment line,
followed by one `Server =` line per entry of `servers`; with `enabled: false` these lines are
commented out.

```yaml
pacman_mirrors:
  "Default mirrors":
    enabled: true
    servers:
      - https://geo.mirror.pkgbuild.com/$repo/os/$arch
      - https://mirror.rackspace.com/archlinux/$repo/os/$arch
      - https://mirror.leaseweb.net/archlinux/$repo/os/$arch

  "Europe - Germany":
    enabled: true
    servers:
      - https://mirror.netcologne.de/artix-linux/$repo/os/$arch
      - http://mirrors.redcorelinux.org/artixlinux/$repo/os/$arch
      - https://mirror.pascalpuffke.de/artix-linux/$repo/os/$arch
      - https://ftp.uni-bayreuth.de/linux/artix-linux/$repo/os/$arch
```

### `pacman_custom_mirrors`

Additional mirror lists, primary useable for Artix. `file` is the path of the list, the other
keys are written like `pacman_mirrors`.

```yaml
pacman_custom_mirrors:
  - file: /etc/pacman.d/mirrorlist-arch
    "ARCH MIRRORS":
      enabled: false
      servers:
        - http://mirror.i3d.net/pub/archlinux/$repo/os/$arch
```

### `pacman_hooks`

One file `/etc/pacman.d/hooks/<name>.hook` per entry. Every key besides `name` and `state`
becomes a section (`trigger` → `[Trigger]`, `action` → `[Action]`). List values are written as one
line per entry, with a trailing `s` of the key removed (`targets` → `Target`).
Entries with `state: absent` are skipped; an existing hook file is not removed.

See the commented example in `defaults/main.yml` and
[alpm-hooks(5)](https://man.archlinux.org/man/alpm-hooks.5).


## Example Playbook

```yaml
- hosts: arch
  become: true
  roles:
    - role: bodsch.core.pacman
```

## Behaviour / Notes

- Writes `/etc/pacman.conf`, `/etc/pacman.d/mirrorlist` and the custom mirror lists, each with a
  backup of the previous file. A change updates the package cache.
- A wrong `sig_level` or a repository without a working mirror can break package installation
  on the host. Keep `core` and `extra` enabled.

## Links

- [pacman.conf(5)](https://archlinux.org/pacman/pacman.conf.5.html)
- [alpm-hooks(5)](https://man.archlinux.org/man/alpm-hooks.5)

## Author and License

- Bodo Schulz
