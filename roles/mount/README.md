# Ansible Role: `bodsch.core.mount`

Manage generic mountpoints

## Requirements

- Collection `ansible.posix` (installed as a dependency of `bodsch.core`).
- The packages for the file systems (for example `nfs-common` / `nfs-utils`, `cifs-utils`)
  must already be installed; the role does not install them (see notes).

## Role Variables

```yaml
mount_fstab: /etc/fstab

mount_smb_share: []
#   - username: "bar"
#     password: "foo"
#     passwordfile: "/tmp/zorg.pass"
#   - username: "foo"
#     password: "bar"
#     passwordfile: "/tmp/foo.pass"

mount_devices: []
#   - source: /dev/mapper/root        # NO default
#     mountpoint: /                   # NO default
#     fstype: ext4                    # NO default
#     opts: noatime,errors=remount-ro # default: "defaults"
#     state: present                  # default: "present"
#     dump: 0                         # default: "0"
#     passno: 1                       # default: "0"
#     fstab: /etc/fstab               # default: "/etc/fstab"
#
#   - source: nfs.example.org:/data
#     mountpoint: /mnt/remote
#     fstype: nfs
#     opts: vers=4,noauto,users,soft,intr,rsize=8192,wsize=8192
#
#   - source: nfs.example.org:/read-only
#     mountpoint: /mnt/readonly
#     opts: defaults,ro
#     fstype: nfs4
#
#   - source: tmpfs
#     mountpoint: /tmp
#     fstype: tmpfs
#     opts: auto,rw,noatime,size=250M,nr_inodes=800k
#     state: present
```

With `mount_fstab` you can specify the fstab file to be generated.
This is especially helpful for tests :)

### `mount_smb_share`

creates passwordfile for smb shares.

| | required | description |
| :--- | :---: | :--- |
| `passwordfile` | **yes** | Path of the credentials file (owner `root`, mode `0640`). |
| `username` | **yes** | |
| `password` | **yes** | |
| `domain` | **no** | Only written when set. |

```yaml
mount_smb_share:
  - username: "bar"
    password: "foo"
    domain: "WORKSPACE"
    passwordfile: "/tmp/.bar.smbcredentials"
```

### `mount_devices`

Each entry is passed to `ansible.posix.mount`.

|              | required | default    | description |
| :---         | :---:    | :---       | :---        |
| `source`     | **yes**  | `-`        | Device or remote path (`src`). |
| `mountpoint` | **yes**  | `-`        | Mount point (`path`). |
| `fstype`     | **yes**  | `-`        |             |
| `opts`       | **no**   | `defaults` |             |
| `state`      | **no**   | `present`  | `present` only writes the fstab entry; use `mounted` to mount it as well. |
| `dump`       | **no**   | `0`        |             |
| `passno`     | **no**   | `0`        |             |
| `fstab`      | **no**   | `mount_fstab` | fstab file for this entry. |

## Example Playbook

```yaml
- hosts: all
  become: true
  roles:
    - role: bodsch.core.mount
```

```yaml
mount_fstab: /tmp/molecule_fstab

mount_smb_share:
  - username: "bar"
    password: "foo"
    passwordfile: "/tmp/zorg.pass"
  - username: "foo"
    password: "bar"
    passwordfile: "/tmp/foo.pass"

mount_devices:

  - source: tmpfs
    mountpoint: /tmp
    fstype: tmpfs
    opts: auto,rw,noatime,size=250M,nr_inodes=800k
    state: present

  - source: nfs.example.org:/data
    mountpoint: /mnt/remote
    fstype: nfs
    opts: vers=4,noauto,users,soft,intr,rsize=8192,wsize=8192
```

## Behaviour / Notes

- **Errors are ignored**: the mount task has `failed_when: false`, so a wrong entry does not
  fail the play. It is also always reported as changed (`changed_when: true`).
- In check mode neither the credentials files nor the mounts are handled; both tasks are skipped.
- The package installation (`tasks/installation.yml`) is disabled in `tasks/main.yml`;
  the package lists in `vars/` have no effect.
- A wrong entry in `/etc/fstab` can stop the host from booting. Test with `mount_fstab`
  pointing to another file first, or use `nofail` in `opts` for network shares.

## Links

- [`ansible.posix.mount`](https://docs.ansible.com/ansible/latest/collections/ansible/posix/mount_module.html)
- [fstab(5)](https://man7.org/linux/man-pages/man5/fstab.5.html)

## Author

- Bodo Schulz
