# Ansible Role: `bodsch.core.openvpn`

Ansible role to install and configure openvpn server.

## Requirements & Dependencies

- Collections `ansible.posix` and `community.general` (installed as dependencies of `bodsch.core`).
- On the managed node the role installs `openvpn`, `easy-rsa`, `procps`, `rsync`, `sshpass` and `iptables`.
- The `bodsch.core.openvpn_crl` module needs the Python library `cryptography` on the server.
- Server and clients must be in the same play: client certificates are created on the server
  for the `openvpn_mobile_clients` of all hosts of the play.

## Role Variables

```yaml
openvpn_directory: /etc/openvpn

openvpn_diffie_hellman_keysize: 2048

openvpn_mtu: 1500
openvpn_mssfix: 1360

openvpn_keepalive:
  interval: 10
  timeout: 120

# server or client
openvpn_type: ""

openvpn_service:
  state: started
  enabled: true

openvpn_systemd: {}
#  requires_services: []

openvpn_logging: {}
#   directory: /var/log/openvpn
#   file: openvpn.log
#   status: status.log
#   verbosity: 3
#   mute: 10
#   append: true

openvpn_easyrsa: {}
#   directory: /etc/easy-rsa
#   openssl_config: ""
#   key_size: 4096
#   ca_expire: 3650
#   cert_expire: 3650
#   crl_days: 180
#   crl_warn:
#     expired: true
#     expire_in_days: 20
#   x509_dn_mode: cn_only
#   # Choices for crypto alg are: (each in lower-case)
#   #  * rsa
#   #  * ec
#   #  * ed
#   crypto_mode: ec
#   rsa_curve: secp384r1
#   # sha256, sha224, sha384, sha512
#   digest: sha512

openvpn_certificate: {}
#   req_country: DE
#   req_province: Hamburg
#   req_city: Hamburg
#   req_org: ACME Inc.
#   req_email: openvpn@acme.inc
#   req_ou: Special Forces
#   req_cn_ca: 'Open VPN'
#   req_cn_server: '{{ ansible_facts.fqdn }}'

openvpn_server:
  name: server
  # external IP of VPN server (EIP)
  external_ip: '' # {{ ansible_facts.default_ipv4.address }}'
  # Which local IP address should OpenVPN
  # listen on? (optional)
  listen_ip: ''
  # valid: 'udp' or 'tcp'
  proto: udp
  # Which TCP/UDP port should OpenVPN listen on?
  port: 1194
  # valid: 'tun' or 'tap'
  # "tun" will create a routed IP tunnel,
  # "tap" will create an ethernet tunnel.
  device: tun
  max_clients: 10
  # https://openvpn.net/community-docs/controlling-a-running-openvpn-process/#status-file
  management:
    hostname: ""
    port: ""
    password: ""
    socket: ""
    client_group: ""

openvpn_persistent_pool: []
#   - name: darillium.matrix.lan
#     state: absent
#     static_ip: 10.8.3.10

openvpn_mobile_clients: []
#   server_name:
#     remote: ""
#     port: 1194
#     proto: udp
#     device: tun
#     ping: 20
#     ping_restart: 45
#     tls_auth:
#       enabled: false

openvpn_config_save_dir: "~/openvpn-configs"

# Use distinct subnets for every VPN server, if client IPs are
# persisted! (ifconfig-pool-persist in openvpn server.conf)
openvpn_subnet: {}
#   ip: 10.8.3.0
#   netmask: 255.255.255.0

openvpn_iptables:
  enabled: false

openvpn_push:
  # List of routes which are propagated to client.
  # Try to keep these nets small!
  routes: []
  #  - net: 172.25.220.0
  #    netmask: 255.255.255.0
  #    gateway: ... (optional)
  dhcp_options:
    domains: []
    dns: []
  # sndbuf: 393216
  # rcvbuf: 393216
```

### Merging with the role defaults

`openvpn_service`, `openvpn_logging`, `openvpn_easyrsa`, `openvpn_certificate`, `openvpn_server`
and `openvpn_push` are merged recursively into the role defaults in `vars/main.yml`
(`openvpn_defaults_*`). Set only the keys you want to change.

### `openvpn_type`

`server` configures an OpenVPN server (PKI, `server.conf`, client certificates).
Any other value (for example `client`) only configures the clients in `openvpn_mobile_clients`.

### `openvpn_systemd`

If OpenVPN has a dependency on another service (e.g. on sshd), then it should be possible 
here to force the service into a corresponding dependency.  
It is used for the client instances (`openvpn-client@<name>`) only, not for the server.

```yaml
openvpn_systemd:
  requires_services:
    - sshd.service
```

### `openvpn_logging`

`verbosity` Set the appropriate level of log  file verbosity.

- `0` is silent, except for fatal errors
- `4` is reasonable for general usage
- `5` and `6` can help to debug connection problems
- `9` is extremely verbose

`mute` Silence repeating messages.  
At most 20 sequential messages of the same message category will be output to the log.


**example**
```yaml
openvpn_logging:
  directory: /var/log/openvpn
  file: openvpn.log
  status: status.log
  verbosity: 3
  mute: 10
  append: true
```

### `openvpn_easyrsa`

The best way to create a PKI for OpenVPN is to separate your CA duty from each server & client.  
The CA should ideally be on a secure environment (whatever that means to you.)  
**Loss/theft of the CA key destroys the security of the entire PKI.**

The crl file has a runtime of 180 days (default).  
After these 180 days have expired, the VPN clients will no longer establish a connection to the server!  
For this reason I have integrated `crl_warn`.  
If `expired` is configured with `true`, each time the role is run, it checks whether the crl file is still valid.  
If the runtime is less than `expire_in_days`, the crl file is automatically renewed.

**example**
```yaml
openvpn_easyrsa:
  directory: /etc/easy-rsa
  openssl_config: ""
  key_size: 4096
  ca_expire: 3650
  cert_expire: 3650
  crl_days: 180
  crl_warn:
    expired: true
    expire_in_days: 20
  x509_dn_mode: cn_only
  # Choices for crypto alg are: (each in lower-case)
  #  * rsa
  #  * ec
  #  * ed
  crypto_mode: ec
  rsa_curve: secp384r1
  # sha256, sha224, sha384, sha512
  digest: sha512
```

### `openvpn_certificate`

**example**
```yaml
openvpn_certificate:
  req_country: DE
  req_province: Hamburg
  req_city: Hamburg
  req_org: ACME Inc.
  req_email: openvpn@acme.inc
  req_ou: Special Forces
  req_cn_ca: 'Open VPN'
  req_cn_server: '{{ ansible_facts.fqdn }}'
```

### `openvpn_server`

`user` / `group` It's a good idea to reduce the OpenVPN daemon's privileges after initialization.

`tls_auth` For extra security beyond that provided by SSL/TLS, create an
"HMAC firewall" to help block DoS attacks and UDP port flooding.

`name` is the **inventory name** of the OpenVPN server host; the client certificates are created
there (`delegate_to`). Default: `server`.

`interface` is the network interface for the masquerading rule (see `openvpn_iptables`).

`management`: with `socket` a unix management socket is configured, with `password` a TCP
management interface on `hostname` (default `127.0.0.1`) and `port` (default `7505`); the
password is stored in `/etc/openvpn/server/mgmt.pass` (mode `0600`). `client_group` creates
that system group and allows it to use the socket.

**example**
```yaml
openvpn_server:
  name: server
  # network interface connected to internal net
  interface: eth0
  # external IP of VPN server (EIP)
  external_ip: '' # {{ ansible_default_ipv4.address }}'
  # Which local IP address should OpenVPN
  # listen on? (optional)
  listen_ip: ''
  # valid: 'udp' or 'tcp'
  proto: udp
  # Which TCP/UDP port should OpenVPN listen on?
  port: 1194
  # valid: 'tun' or 'tap'
  # "tun" will create a routed IP tunnel,
  # "tap" will create an ethernet tunnel.
  device: tun
  max_clients: 10
  tls_auth:
    enabled: true
  cipher: AES-256-GCM
  user: nobody
  group: nogroup
```

### `openvpn_mobile_clients`

A list of clients. Certificates for all of them are created (or revoked) on the server.

- **static clients** (`roadrunner: false`) are configured on the host that lists them, as an
  OpenVPN client instance (`openvpn-client@<name>` on systemd). The certificates are taken from the
  server named in `remote`.
- **roadrunners** (`roadrunner: true`) get an inline `.ovpn` file on the server under
  `/root/vpn-configs`. It uses the server settings (`openvpn_server.external_ip` or the default IPv4
  address, `port`, `proto`, `device`), not the client keys below.

You can also transfer the `.ovpn` files to the Ansible controller.  
To do this, `openvpn_config_save_dir` must be configured accordingly (default `~/openvpn-configs`).

`tls_auth` is recommended when is activated in `openvpn_server`!

| variable       | default       | description |
| :---           | :---          | :---        |
| `name`         | `-`           | Certificate common name and client name. |
| `state`        | `present`     | `absent` revokes the certificate. |
| `roadrunner`   | `false`       |  |
| `remote`       | `-`           | Inventory name / address of the server (static clients). |
| `port`         | `-`           | Required for static clients. |
| `proto`        | `-`           | Required for static clients. |
| `device`       | `-`           | Required for static clients. |
| `cert`         | `-`           | Certificate file name, e.g. `<name>.crt` (static clients). |
| `key`          | `-`           | Key file name, e.g. `<name>.key` (static clients). |
| `tls_auth`     | `-`           | `enabled: true` uses the `ta.key` of the server. |

`ping` and `ping_restart` are accepted but have no effect; the client configuration always uses
`ping 20` and `ping-restart 45`.

**example**
```yaml
openvpn_mobile_clients:
  - name: molecule_static
    state: present
    remote: server
    port: 1194
    proto: udp
    device: tun
    cert: molecule_static.crt
    key: molecule_static.key

  - name: roadrunner_one
    state: present
    roadrunner: true
```

### `openvpn_persistent_pool`

Fixed client addresses; one file per client in `/etc/openvpn/client/<name>`. `state: absent` removes it.

**example**
```yaml
openvpn_persistent_pool:
  - name: molecule_mobile
    state: present
    static_ip: 10.8.3.10
```

### `openvpn_subnet`

Configure server mode and supply a VPN subnet for OpenVPN to draw client addresses from.
The server will take the first address for itself, the rest will be made available to clients.

Use distinct subnets for every VPN server, if client IPs are persisted!
(`ifconfig-pool-persist` in openvpn `server.conf`)

Both `ip` and `netmask` are required; without them `server.conf` has no `server` line.

**example**
```yaml
openvpn_subnet:
  ip: 10.8.3.0
  netmask: 255.255.255.0
```

### `openvpn_push`

Configuration options that can be pushed to the VPN client.

```yaml
openvpn_push:
  routes: []
  route_gateway: ""
  dhcp_options:
    domains: []
    dns: []
  sndbuf: 393216
  rcvbuf: 393216
```

`route_gateway`: when set, `push "redirect-gateway <value>"` is written (for example `def1`).

#### `routes`

Push routes to the client to allow it to reach other private subnets behind the server.  
Remember that these private subnets will also need to know to route the OpenVPN client address pool
(10.8.0.0/255.255.255.0) back to the OpenVPN server.

List of routes which are propagated to client. Try to keep these nets small!

**example**
```yaml
openvpn_push:
  routes:
    - net: 10.8.3.0
      netmask: 255.255.255.0
```

#### `dhcp_options.dns`

**example**
```yaml
openvpn_push:
  dhcp_options:
    dns:
      - 10.15.0.2
      - 10.15.0.5
```

#### `dhcp_options.domains`

**example**
```yaml
openvpn_push:
  dhcp_options:
    domains:
      - matrix.vpn
      - customer.vpn
```

### `openvpn_iptables`

With `enabled: true` the role adds a `MASQUERADE` rule for `openvpn_subnet` on
`openvpn_server.interface` and sets `net.ipv4.ip_forward = 1` in `/etc/sysctl.conf`.

**example**
```yaml
openvpn_iptables:
  enabled: false
```

## Example Playbook

```yaml
- hosts: vpn
  become: true
  roles:
    - role: bodsch.core.openvpn
```

### Example configuration for a openvpn server with 2 clients


#### example configuration for mobile clients

```yaml

openvpn_type: server

openvpn_persistent_pool:
  - name: client1.example.com
    state: present
    static_ip: 172.25.0.10
  - name:  client2.example.com
    state: present
    static_ip: 172.25.0.11

openvpn_subnet:
  ip: 172.25.0.0
  netmask: 255.255.255.0

openvpn_push:
  routes:
    - net: 172.25.0.0
      netmask: 255.255.255.0
```

#### example configuration for static client 1

```yaml
openvpn_type: client

openvpn_mobile_clients:
  - name: client1.example.com
    remote: vpn.example.com
    port: 1194
    proto: udp
    device: tun
    ping: 20
    ping_restart: 45
    cert: client1.example.com.crt
    key: client1.example.com.key
    tls_auth:
      enabled: true
```


#### example configuration for roadrunner client

```yaml
openvpn_type: server

openvpn_mobile_clients:
  - name: client2.example.com
    remote: vpn.example.com
    roadrunner: true
    port: 1194
    proto: udp
    device: tun
    ping: 20
    ping_restart: 45
    cert: client2.example.com.crt
    key: client2.example.com.key
    tls_auth:
      enabled: true
```

## Behaviour / Notes

- In check mode the role does nothing (all tasks are skipped).
- The server creates the PKI with Easy-RSA in `openvpn_easyrsa.directory`. The CRL is checked on
  every run; with `crl_warn.expired: true` it is renewed when it expires within `expire_in_days`.
- `ca.crt` and `ta.key` are fetched to the controller, into `$CUSTOM_LOCAL_TMP_DIRECTORY` or
  `~/.cache/ansible/openvpn`. Archives with client keys are kept on the server in `/root/vpn-configs`.
- Changes to `server.conf` and the client configurations restart the service. Errors when starting
  or restarting the service are ignored (`failed_when: false`).
- Make sure the server's own SSH access does not depend on the VPN before you push routes or
  `route_gateway`, or you can lose the connection.

## Links

- [OpenVPN reference manual](https://openvpn.net/community-resources/reference-manual-for-openvpn-2-6/)
- [Easy-RSA](https://easy-rsa.readthedocs.io/)

## Author

- Bodo Schulz
