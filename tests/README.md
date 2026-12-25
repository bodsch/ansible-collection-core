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
| `plugins/filter/test_filter_loading.py` | Filter files load, export callables, no filter name is defined twice; `plugins/filter/<name>.yml` docs parse and name an existing filter. Empty doc stubs are skipped. |
| `plugins/lookup/test_lookup_loading.py` | Lookups provide a `LookupModule` and a DOCUMENTATION with the right name. |

Only plugin files committed to git are tested (`git ls-files`), so a local run sees
the same files as CI; uncommitted work in progress is left out. Files ending in
`save`/`obsolate` and the `plugins/modules/obsolete/` directory are never tested.
Outside a git checkout every file counts.

`tests/unit/helpers.py` holds the shared pieces: argument_spec capture, doc parsing,
`blocked_imports()` and a `FakeModule` for testing a module's `run()` without Ansible.

### Known issues

Drift that is known but not fixed yet is listed in a `KNOWN_ISSUES` dict at the top of
each test file and marked `xfail(strict=True)`. When a plugin gets fixed, its test
passes unexpectedly and **fails** the run: remove the entry then. Do not add entries
for new code: fix the code.

### CI

`.github/workflows/plugins.yml` runs sanity (`plugins/`, `tests/unit/`) and the unit tests
with ansible-core 2.17 (Python 3.10), 2.18 (Python 3.11) and the latest release.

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
