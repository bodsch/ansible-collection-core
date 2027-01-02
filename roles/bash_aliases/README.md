# Ansible Role: `bodsch.core.bash_aliases`

Manage generic bash aliases and functions for many users in one task, using the
[`bodsch.core.bash_aliases`](../../plugins/modules/bash_aliases.py) module.

## Requirements

- The users must exist on the target host.

## Role Variables

```yaml
# Common (für alle User) – wird pro User mit dessen eigenen Listen zusammengeführt
bash_alias_common_aliases: []
bash_alias_common_functions: []

# Multi-User Definition
# Beispiel:
# bash_alias_users:
#   - name: alice
#     aliases: [...]
#     functions: [...]
#   - name: bob
#     aliases: [...]
#     functions: [...]
bash_alias_users: []
```

### Aliases and functions

An alias is a mapping with `alias` and `command` (both required) and an optional
`comment`. A function is a mapping with `name` and `content` (both required) and
an optional `comment`.

`bash_alias_common_aliases` and `bash_alias_common_functions` are written for every
user, before the user's own entries.

### Users

Each entry of `bash_alias_users` accepts these keys; other keys are rejected:

| Key | Default | Description |
|:----|:--------|:------------|
| `name` | (required) | User name. |
| `aliases` | `[]` | Aliases of this user. |
| `functions` | `[]` | Functions of this user. |
| `aliases_filename` | `.bash_aliases` | Alias file in the user's home directory. |
| `functions_filename` | `.bash_functions` | Function file in the user's home directory. |
| `bashrc_filename` | `.bashrc` | bashrc file in the user's home directory. |
| `manage_bashrc` | `true` | Add a marker block to the bashrc that sources both files. |

## Example Playbook

```yaml
- hosts: all
  become: true
  roles:
    - role: bodsch.core.bash_aliases
```

```yaml
bash_alias_common_aliases:
  - alias: ll
    command: "ls -lah"

bash_alias_users:
  - name: alice
    aliases:
      - alias: foo
        command: "echo 'foo'"
    functions:
      - name: mkcd
        comment: create a directory and change into it
        content: |
          mkdir -p "$1" && cd "$1"
  - name: bob
    manage_bashrc: false
```

## Behaviour / Notes

- All users are handled by one module call (`state: present`, `backup: true`).
- The alias and function files are written with mode `0644` and owned by the user.
- With `manage_bashrc: true` the bashrc gets a block between
  `# BEGIN ANSIBLE MANAGED BASH ALIASES` and `# END ANSIBLE MANAGED BASH ALIASES`.
  A missing bashrc is created with that block only.
- Before a file is changed, a backup copy is kept next to it.
- An unknown user does not stop the other users; the task fails at the end and
  lists the failed users.
- Check mode is supported.

## Links

- [Bash Reference Manual: Aliases](https://www.gnu.org/software/bash/manual/html_node/Aliases.html)
- [Bash Reference Manual: Shell Functions](https://www.gnu.org/software/bash/manual/html_node/Shell-Functions.html)

## Author

- Bodo Schulz
