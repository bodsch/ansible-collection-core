# Ansible Role: `bodsch.core.sysctl`

Configure sysctl on your system.

## Role Variables

```yaml
sysctl_directory: /etc/sysctl.d

sysctl_rules: []
#   - name: sshd
#     rules:
#       net.ipv4.ip_nonlocal_bind: 1
#       net.ipv6.ip_nonlocal_bind: 1
#   - name: openvpn
#     rules:
#       net.ipv4.ip_forward: 1

sysctl_reload: true
```

### `sysctl_rules`

One file `{{ sysctl_directory }}/<name>.conf` per entry, with one `key = value` line per
entry of `rules`. Files of entries that are removed from the list stay on the host.

### `sysctl_reload`

Load the changed settings with `sysctl --load` (errors are ignored).

## Example Playbook

```yaml
- hosts: all
  become: true
  roles:
    - role: bodsch.core.sysctl
```

```yaml
sysctl_rules:
  - name: sshd
    rules:
      net.ipv4.ip_nonlocal_bind: 1
      net.ipv6.ip_nonlocal_bind: 1
  - name: openvpn
    rules:
      net.ipv4.ip_forward: 1
```

## Behaviour / Notes

- Installs `procps`.
- **`/etc/sysctl.conf` is replaced** by a file that contains only comments. Settings kept there
  (for example `net.ipv4.ip_forward` written by the `bodsch.core.openvpn` role with
  `openvpn_iptables.enabled`) are lost; put them into `sysctl_rules` instead.
- `/etc/sysctl.d` is always created, also when `sysctl_directory` points elsewhere.
- The rule files are not written inside Docker containers (Docker guest with a container connection).
- The handler loads only the file of the **last** entry of `sysctl_rules`, whichever file changed.
  Changes in other files take effect after the next reboot or `sysctl --system`.

## Links

- [sysctl.d(5)](https://man7.org/linux/man-pages/man5/sysctl.d.5.html)
- [sysctl(8)](https://man7.org/linux/man-pages/man8/sysctl.8.html)

## Author

- Bodo Schulz
