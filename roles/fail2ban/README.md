# Ansible Role: `bodsch.core.fail2ban`

An Ansible Role that installs and configure fail2ban on Debian/Ubuntu, ArchLinux and ArtixLinux (mabybe also on other `openrc` based Systemes).

## Role Variables

Available variables are listed below, along with default values (see `defaults/main.yaml`):

```yaml
# "ignoreip" can be an IP address, a CIDR mask or a DNS host
fail2ban_ignoreips:
  - 127.0.0.1/8

fail2ban_conf: {}

fail2ban_jail: {}

fail2ban_path_definitions:
  # ARTIX - ArchLinux based, buth without systemd
  artixlinux:
    includes:
      before: paths-common.conf
      after: paths-overrides.local
    defaults:
      syslog_mail: /var/log/mail.log
      # control the `mail.warn` setting, see `/etc/rsyslog.d/50-default.conf` (if commented `mail.*` wins).
      # syslog_mail_warn = /var/log/mail.warn
      syslog_mail_warn: '%(syslog_mail)s'
      syslog_user: /var/log/user.log
      syslog_daemon: /var/log/daemon.log
      auth_log: /var/log/auth.log
  # ARCH
  archlinux:
    includes:
      before: paths-common.conf
      after: paths-overrides.local
    defaults:
      apache_error_log: /var/log/httpd/*error_log
      apache_access_log: /var/log/httpd/*access_log
      exim_main_log: /var/log/exim/main.log
      mysql_log:
        - /var/log/mariadb/mariadb.log
        - /var/log/mysqld.log
      roundcube_errors_log: /var/log/roundcubemail/errors
      # These services will log to the journal via syslog, so use the journal by
      # default.
      syslog_backend: systemd
      sshd_backend: systemd
      dropbear_backend: systemd
      proftpd_backend: systemd
      pureftpd_backend: systemd
      wuftpd_backend: systemd
      postfix_backend: systemd
      dovecot_backend: systemd

fail2ban_jails: []

fail2ban_actions: []

fail2ban_filters: []
```

### Merging with the role defaults

The role ships its own defaults in `vars/main.yaml` and merges your variables into them:

| Variable | Role default | Merge |
|:---------|:-------------|:------|
| `fail2ban_conf` | `fail2ban_defaults_conf` (log level, log target, socket, pid file, database) | recursive (`combine(recursive=True)`) |
| `fail2ban_jail` | `fail2ban_defaults_jail` (`[DEFAULT]` settings and actions of `jail.conf`) | recursive |
| `fail2ban_jails` | `fail2ban_defaults_jails`: `ssh`, `ssh-unknown-user`, `ssh-breakin`, `ssh-ddos`, all disabled | by `name`; an entry with the same name replaces the keys it sets (not recursive) |
| `fail2ban_filters` | `fail2ban_defaults_filters`: `sshd-break-in`, `sshd-unknown-user`, `sshd-ddos`, `nginx-botsearch` | by `name`, like the jails |
| `fail2ban_actions` | `fail2ban_defaults_actions`: none | by `name`, like the jails |

### `fail2ban_ignoreips`

Written to `ignoreip` in `jail.conf`. Each entry can be an IP address, a CIDR mask or a DNS host.
This is the only place for it: `fail2ban_jail.default.ignoreips` is not used by the templates.

### `fail2ban_conf`

Settings of `/etc/fail2ban/fail2ban.conf` below `default`: `loglevel`, `logtarget`,
`syslogsocket`, `socket`, `pidfile`, `allowipv6` (only `auto`, `true` or `false`),
`dbfile`, `dbpurgeage`, `dbmaxmatches`.
`definition` and `thread` are accepted but not written.

### `fail2ban_jail`

`[DEFAULT]` section of `/etc/fail2ban/jail.conf`:

- `default`: `bantime`, `findtime`, `maxretry`, `backend` (`pyinotify`, `gamin`, `polling`, `systemd`
  or `auto`), `usedns`, `logencoding` and `jails_enabled` (the default for `enabled`).
- `actions`: `destemail`, `sender`, `mta`, `protocol`, `chain`, `banaction`.
- `includes.before` is set per distribution (`paths-debian.conf`, `paths-arch.conf`, `paths-artix.conf`);
  `includes.after` is not written.

### `fail2ban_jails`

One section per jail in `/etc/fail2ban/jail.local`. `name` is required, `enabled`
defaults to `fail2ban_jail.default.jails_enabled` (`false` unless set); every other key is
written as it is (lists are joined with spaces).

When `fail2ban_jail.default.backend` is `systemd`, a `logpath` that is empty or contains
`%(auth_log)s` is dropped, so the jail reads the journal; other log paths are kept.

### `fail2ban_path_definitions`

One file `/etc/fail2ban/paths-<key>.conf` per key, with one section per sub key
(`includes` → `[INCLUDES]`, `defaults` → `[DEFAULTS]`). Strings, numbers and lists are written.

### `fail2ban_filters`

```yaml
fail2ban_filters:
  - name: sshd-break-in
    author: bodsch
    definition:
      failregex:
        - 'sshd\[\S*\]: Address <HOST> (.*) POSSIBLE BREAK-IN ATTEMPT!'
      ignoreregex: ''

  - name: sshd-unknown-user
    author: bodsch
    description: |
      The regex should math against

      # Invalid user <USER> from <HOST> port 54520
      # Connection closed by invalid user <USER> <HOST> port 54520 [preauth]
    includes:
      before: common.conf
    definition:
      daemon: sshd
      failregex:
        - '^[iI]nvalid user <F-USER>.*?</F-USER> (?:from )?<HOST>'
        - '^Connection closed by invalid user <F-USER>.*?</F-USER>?<HOST>'
      ignoreregex: ''

  - name: sshd-ddos
    author: bodsch
    description: |
      The regex here also relates to a exploit:

      http://www.securityfocus.com/bid/17958/exploit
      The example code here shows the pushing of the exploit straight after
      reading the server version. This is where the client version string normally
      pushed. As such the server will read this unparsible information as
      "Did not receive identification string".
    includes:
      before: common.conf
    definition:
      daemon: sshd
      failregex:
        - '^%(__prefix_line)sDid not receive identification string from <HOST>\s*$'
      ignoreregex: ''

  - name: nginx-botsearch
    author: Frantisek Sumsal
    description: |
      Fail2Ban filter to match web requests for selected URLs that don't exist

      DEV Notes:
      Based on apache-botsearch filter
    includes:
      before: botsearch-common.conf
    definition:
      failregex:
        - '^<HOST> \- \S+ \[\] \"(GET|POST|HEAD) \/<block> \S+\" 404 .+$'
        - '^ \[error\] \d+#\d+: \*\d+ (\S+ )?\"\S+\" (failed|is not found) \(2\: No such file or directory\), client\: <HOST>\, server\: \S*\, request: \"(GET|POST|HEAD) \/<block> \S+\"\, .*?$'
      ignoreregex: ''
      datepattern:
        - '{^LN-BEG}%%ExY(?P<_sep>[-/.])%%m(?P=_sep)%%d[T ]%%H:%%M:%%S(?:[.,]%%f)?(?:\s*%%z)?'
        - '^[^\[]*\[({DATE})'
        - '{^LN-BEG}'
```

### `fail2ban_actions`

```yaml
fail2ban_actions:
  - name: iptables-common
    includes:
      after:
        - iptables-blocktype.local
        - iptables-common.local
    definition:
      actionflush:
        - '<iptables> -F f2b-<name>'

    init:
      name: default
      chain: INPUT
      port: ssh
      #  Values:  [ tcp | udp | icmp | all ] Default: tcp
      protocol: tcp
      blocktype: 'REJECT --reject-with icmp-port-unreachable'
      returntype: RETURN
      lockingopt: '-w'
      iptables: 'iptables <lockingopt>'
    init_ipv6:
      blocktype: 'REJECT --reject-with icmp6-port-unreachable'
      iptables: 'ip6tables <lockingopt>'

  - name: iptables
    includes:
      before: iptables-common.conf
    definition:
      actionstart:
        - '<iptables> -N f2b-<name>'
        - '<iptables> -A f2b-<name> -j <returntype>'
        - '<iptables> -I <chain> -p <protocol> --dport <port> -j f2b-<name>'
      actionstop:
        - '<iptables> -D <chain> -p <protocol> --dport <port> -j f2b-<name>'
        - '<actionflush>'
        - '<iptables> -X f2b-<name>'
      actioncheck:
        - '<iptables> -n -L <chain> | grep -q "f2b-<name>[ \t]"'
      actionban:
        - '<iptables> -I f2b-<name> 1 -s <ip> -j <blocktype>'
      actionunban:
        - '<iptables> -D f2b-<name> -s <ip> -j <blocktype>'

  - name: ufw
    author: Guilhem Lettron
    description: |
      Fail2Ban action configuration file for ufw

      You are required to run "ufw enable" before this will have any effect.

      The insert position should be appropriate to block the required traffic.
      A number after an allow rule to the application won't be of much use.

      Enhancements: Daniel Black

    definition:
      actionstart:
      actionstop:
      actioncheck:
      actionban:
        - '[ -n "<application>" ] && app="app <application>"'
        - 'ufw insert <insertpos> <blocktype> from <ip> to <destination> $app'
      actionunban:
        - '[ -n "<application>" ] && app="app <application>"'
        - 'ufw delete <blocktype> from <ip> to <destination> $app'
    init:
      insertpos: 1
      blocktype: reject
      destination: any
      application: ''
```

## Example Playbook

```yaml
- hosts: all
  become: true
  roles:
    - role: bodsch.core.fail2ban
```

see into [molecule test](molecule/default/converge.yml) and [configuration](molecule/default/group_vars/all/vars.yml)

```yaml
fail2ban_ignoreips:
  - 127.0.0.1/8
  - 192.168.0.0/24

fail2ban_conf:
  default:
    loglevel: INFO
    logtarget: "/var/log/fail2ban.log"
    syslogsocket: auto
    socket: /run/fail2ban/fail2ban.sock
    pidfile: /run/fail2ban/fail2ban.pid
    allowipv6: ""
    dbfile: /var/lib/fail2ban/fail2ban.sqlite3
    dbpurgeage: 1d
    dbmaxmatches: 10
  definition: {}
  thread:
    stacksize: 0

fail2ban_jail:
  default:
    bantime: 600
    maxretry: 3
    findtime: 3200
    backend: auto
    usedns: warn
    logencoding: auto
    jails_enabled: false
  actions:
    destemail: root@localhost
    sender: root@localhost
    mta: sendmail
    protocol: tcp
    chain: INPUT
    banaction: iptables-multiport

fail2ban_jails:
  - name: ssh
    enabled: true
    port: ssh
    filter: sshd
    logpath: /var/log/authlog.log
    findtime: 3200
    bantime: 86400
    maxretry: 2
  - name: ssh-breakin
    enabled: true
    port: ssh
    filter: sshd-break-in
    logpath: /var/log/authlog.log
    maxretry: 2
  - name: ssh-ddos
    enabled: true
    port: ssh
    filter: sshd-ddos
    logpath: /var/log/authlog.log
    maxretry: 2

fail2ban_filters: []
fail2ban_actions: []
```

## Behaviour / Notes

- Installs `fail2ban` (`fail2ban-openrc` on ArchLinux and ArtixLinux with OpenRC), then starts and enables the service.
- Writes `fail2ban.conf`, `jail.conf` (both with a backup of the previous file), `jail.local`,
  `paths-<key>.conf`, `filter.d/<name>.conf` and `action.d/<name>.conf` below `/etc/fail2ban`.
- Changes to `fail2ban.conf`, `jail.conf` and `jail.local` restart fail2ban.
  Changes to filters, actions and path files do **not** restart it.
- Make sure your own addresses are in `fail2ban_ignoreips` before enabling jails, or you can lock yourself out.

## Links

- [fail2ban](https://github.com/fail2ban/fail2ban)
- [jail.conf(5)](https://manpages.debian.org/stable/fail2ban/jail.conf.5.en.html)

## Author

- Bodo Schulz
