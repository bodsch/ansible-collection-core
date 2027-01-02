# Ansible Role: `bodsch.core.logrotate`

Installs logrotate and provides an easy way to setup additional logrotate scripts by
specifying a list of directives.

## Role Variables

```yaml
logrotate_global:
  # frequency
  #  - hourly
  #    Log files are rotated every hour.
  #    Note that usually logrotate is configured to be run by cron daily.
  #    You have to change this configuration and run logrotate hourly to be able
  #    to really rotate logs hourly.
  #  - daily
  #    Log files are rotated every day.
  #  - weekly
  #    Log  files are rotated once each weekday,
  #    or if the date is advanced by at least 7 days since the last rotation (while ignoring the exact time).
  #    The weekday interpretation is following:
  #      0 means Sunday,
  #      1 means Monday,
  #      ...,
  #      6 means Saturday;
  #    the special value 7 means each 7 days, irrespectively of weekday.
  #    Defaults to 0 if the weekday argument is omitted.
  #  - monthly
  #    Log files are rotated the first time logrotate is run in a month (this is normally on the first day of the month).
  #  - yearly
  #    Log files are rotated if the current year is not the same as the last rotation.
  #
  rotate_log: weekly
  # restrict maximum size of log files
  # Log files are rotated only if they grow bigger than size bytes.
  # If size is followed by k, the size is assumed to be in kilobytes.
  # If the M is used, the size is in megabytes, and if G is used, the size is in gigabytes.
  # So size 100, size 100k, size 100M and size 100G are all valid.
  # This option is mutually exclusive with the time interval options,
  # and it causes log files to be rotated without regard for the last rotation time,
  # if specified after the time criteria (the last specified option takes the precedence).
  rotate_size: '' # 20M
  # Rotate log files set under this user and group instead of using default user/group (usually root)
  # su_user specifies the user used for rotation and
  # su_group specifies the group used for rotation
  su_user: ''
  su_group: ''
  # Log files are rotated count times before being removed or mailed to the address specified in a mail directive.
  # If count is 0, old versions are removed rather than rotated.
  # If count is -1, old logs are not removed at all, except they are affected by maxage
  # (use with caution, may waste performance and disk space).
  rotate: 2
  # create new (empty) log files after rotating old ones
  create: true
  # use date as a suffix of the rotated file
  dateext: true
  # if you want your log files compressed
  compress: true
  # taboo extension list
  # At startup, the taboo extension list ,
  # v, .cfsaved, .disabled, .dpkg-bak, .dpkg-del, .dpkg-dist,
  # .dpkg-new, .dpkg-old, .rhn-cfg-tmp-*, .rpmnew, .rpmorig,
  # .rpmsave, .swp, .ucf-dist, .ucf-new, .ucf-old, ~
  # for arch based distribution, you can add her:
  # .pacorig, .pacnew, .pacsave
  tabooext: []
  # Logs are moved into directory for rotation
  # e.g. /var/log/archive
  archive_directory: ''

logrotate_conf_dir: "/etc/logrotate.d"

logrotate_scripts: {}
#   audit:
#     path: /var/log/audit/audit.log
#     description: |
#       rotate all audit logs
#     options:
#       - weekly
#       - rotate 4
#       - missingok
#       - notifempty
#       - delaycompress
#     scripts:
#       prerotate: systemctl stop auditd.service > /dev/null
#       postrotate: systemctl start auditd.service > /dev/null
#       foo: failed

logroate_disable_systemd: true
```

### `logrotate_global`

Written to `/etc/logrotate.conf`. Merged recursively into the role defaults in `vars/main.yml`.

- `rotate_log`: `daily`, `weekly`, `monthly` or `yearly`; any other value (also `hourly`) writes `weekly`.
- `su_user` / `su_group`: `su` is only written when both are set.
- `rotate_size`, `archive_directory` (`olddir`, the directory is created): only written when not empty.
- `create`, `dateext`, `compress`: written when true.
- `tabooext`: added to the built-in list (`tabooext + ...`).

### `logrotate_scripts`

A dictionary of logrotate scripts and the directives to use for the rotation.
Each key becomes a file `{{ logrotate_conf_dir }}/<key>`.

* `state` - create (`present`) or remove (`absent`) configuration. default: `present`
* `path` - Path to point logrotate to for the log rotation
* `paths` - A list of paths to point logrotate to for the log rotation (used when `path` is not set).
* `description` - One line, written as a comment.
* `options` - List of directives for logrotate, view the logrotate man page for specifics
* `scripts` - Dict of scripts for logrotate; only `prerotate` and `postrotate` are written, other keys are ignored.

A script without `path` and `paths` produces a file with only the comment.

```yaml
logrotate_scripts:
  audit:
    path: /var/log/audit/audit.log
    description: |
      rotate all audit logs
    options:
      - weekly
      - rotate 4
      - missingok
      - notifempty
      - delaycompress
    scripts:
      prerotate: systemctl stop auditd.service > /dev/null
      postrotate: systemctl start auditd.service > /dev/null
      foo: failed
```

```yaml
logrotate_scripts:
  nginx:
    paths:
      - /var/log/nginx/*/*.log
      - /var/log/nginx/*.log
    options:
      - weekly
      - rotate 2
      - missingok
      - notifempty
      - compress
      - sharedscripts
      - create 0644 http log
      - su root http
    scripts:
      postrotate: test ! -r /run/nginx.pid || kill -USR1 $(cat /run/nginx.pid)
```

### `logroate_disable_systemd`

(The variable name is spelled this way.)

- `true` (default): on systemd hosts `logrotate.timer` is stopped and disabled; logrotate runs from `/etc/cron.daily/logrotate`.
- `false`: the timer is left as it is, and the cron script exits on systemd hosts, so the timer does the work.

## Example Playbook

```yaml
- hosts: all
  become: true
  roles:
    - role: bodsch.core.logrotate
```

see into [molecule test](molecule/default/converge.yml) and [configuration](molecule/default/group_vars/all/vars.yml)

## Behaviour / Notes

- Installs `logrotate`, writes `/etc/logrotate.conf` and `/etc/cron.daily/logrotate`.
- `/etc/logrotate.conf` always includes `/etc/logrotate.d`. If you change `logrotate_conf_dir`,
  the scripts written there are **not** read by logrotate.
- A multi-line `description` breaks the generated file: only the first line is commented.

## Links

- [logrotate(8)](https://man7.org/linux/man-pages/man8/logrotate.8.html)

## Author

- Bodo Schulz
