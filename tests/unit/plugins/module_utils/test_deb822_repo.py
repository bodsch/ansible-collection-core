# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""module_utils/deb822_repo.py: Deb822RepoSpec and Deb822RepoManager, used by apt_sources.

Files are real (temp dir). Faked are only the transports: fetch_url (HTTP) and
run_command (dpkg-deb, dpkg-query, apt-get, gpg). The fake dpkg-deb fails for a
missing .deb, like the real one.
"""

from __future__ import annotations

import io
import os
import stat

import pytest

from ansible_collections.bodsch.core.plugins.module_utils import deb822_repo
from ansible_collections.bodsch.core.plugins.module_utils.deb822_repo import Deb822RepoManager, Deb822RepoSpec

from ansible_collections.bodsch.core.tests.unit.helpers import FakeModule

KEY = b"\x99\x01binary-keyring"
DEB = b"!<arch>\nkeyring-deb"


class Failed(Exception):
    pass


class AptModule(FakeModule):
    """Fake transport for dpkg/apt/gpg; installed packages live in self.installed."""

    def __init__(self, tmpdir):
        super().__init__({})
        self.tmpdir = str(tmpdir)
        self.installed = {}
        self.deb_fields = ("example-archive-keyring", "2024.1")

    def fail_json(self, **kwargs):
        self.fail_args = kwargs
        raise Failed(kwargs["msg"])

    def atomic_move(self, src, dest):
        os.replace(src, dest)

    def run_command(self, cmd, check_rc=False, **kwargs):
        cmd = [os.path.basename(cmd[0])] + list(cmd[1:])  # tools come from get_bin_path
        self.commands.append(cmd)
        if cmd[:2] == ["dpkg-deb", "--field"]:
            if not os.path.isfile(cmd[2]):
                return 2, "", f"dpkg-deb: error: failed to read archive '{cmd[2]}': No such file or directory"
            name, version = self.deb_fields
            return 0, f"Package: {name}\nVersion: {version}\n", ""
        if cmd[:2] == ["dpkg-deb", "-c"]:
            if not os.path.isfile(cmd[2]):
                return 2, "", "No such file or directory"
            return 0, "-rw-r--r-- root/root 1234 2024-01-01 00:00 ./usr/share/keyrings/example-archive-keyring.gpg\n", ""
        if cmd[0] == "dpkg-query" and cmd[1] == "--show":
            version = self.installed.get(cmd[-1])
            return (0, version, "") if version else (1, "", "no packages found")
        if cmd[:3] == ["apt-get", "-y", "install"]:
            name, version = self.deb_fields
            self.installed[name] = version
            return 0, "", ""
        if cmd[:2] == ["gpg", "--show-keys"]:
            return 0, "pub:-:4096:1:ABCDEF:\n", ""
        return 0, "", ""


@pytest.fixture
def served(monkeypatch):
    """Map URL -> bytes served by the fake fetch_url."""
    content = {}

    def fetch_url(module, url, method="GET"):
        if url not in content:
            return None, {"status": 404, "msg": "Not Found"}
        return io.BytesIO(content[url]), {"status": 200, "msg": "OK"}

    monkeypatch.setattr(deb822_repo, "fetch_url", fetch_url)
    return content


@pytest.fixture
def mng(tmp_path):
    module = AptModule(tmp_path / "tmp")
    os.makedirs(module.tmpdir)
    return Deb822RepoManager(module)


def spec(**kwargs):
    values = dict(
        types=["deb"], uris=["https://repo.example.com/debian"], suites=["bookworm"],
        components=["main"], architectures=["amd64"], enabled=True,
        signed_by="/etc/apt/keyrings/example.gpg",
    )
    values.update(kwargs)
    return Deb822RepoSpec(**values)


def mode_of(path):
    return stat.S_IMODE(os.stat(path).st_mode)


# --- Deb822RepoSpec ------------------------------------------------------------------


def test_render():
    assert spec().render() == (
        "Types: deb\n"
        "URIs: https://repo.example.com/debian\n"
        "Suites: bookworm\n"
        "Components: main\n"
        "Architectures: amd64\n"
        "Enabled: yes\n"
        "Signed-By: /etc/apt/keyrings/example.gpg\n"
    )


def test_render_path_suite_without_components():
    text = spec(suites=["./"], components=[], architectures=[], enabled=False, signed_by=None).render()
    assert text == "Types: deb\nURIs: https://repo.example.com/debian\nSuites: ./\nEnabled: no\n"


@pytest.mark.parametrize(
    "kwargs, match",
    [
        ({"types": []}, "'types' must not be empty"),
        ({"suites": ["./"]}, "components' must be empty"),
        ({"components": []}, "at least one 'component'"),
    ],
)
def test_validate(kwargs, match):
    with pytest.raises(ValueError, match=match):
        spec(**kwargs).render()


@pytest.mark.parametrize("name, ok", [("example.sources", True), ("ex ample.sources", False), ("example.list", False)])
def test_validate_filename(mng, name, ok):
    if ok:
        mng.validate_filename(name)
    else:
        with pytest.raises(ValueError):
            mng.validate_filename(name)


# --- ensure_repo_file ----------------------------------------------------------------


def test_repo_file_created_then_unchanged(mng, tmp_path):
    path = str(tmp_path / "example.sources")

    assert mng.ensure_repo_file(repo_path=path, spec=spec(), mode=0o644, check_mode=False).changed is True
    assert mode_of(path) == 0o644
    assert mng.ensure_repo_file(repo_path=path, spec=spec(), mode=0o644, check_mode=False).changed is False


def test_repo_file_check_mode_writes_nothing(mng, tmp_path):
    path = str(tmp_path / "example.sources")
    assert mng.ensure_repo_file(repo_path=path, spec=spec(), mode=0o644, check_mode=True).changed is True
    assert not os.path.exists(path)


@pytest.mark.parametrize("check_mode", [False, True])
def test_repo_file_mode_drift_is_reported(mng, tmp_path, check_mode):
    """A wrong mode used to be fixed silently (changed=False), and not predicted in check mode."""
    path = str(tmp_path / "example.sources")
    mng.ensure_repo_file(repo_path=path, spec=spec(), mode=0o644, check_mode=False)
    os.chmod(path, 0o600)

    result = mng.ensure_repo_file(repo_path=path, spec=spec(), mode=0o644, check_mode=check_mode)

    assert result.changed is True
    assert mode_of(path) == (0o600 if check_mode else 0o644)


# --- key: download -------------------------------------------------------------------


def key_cfg(tmp_path, **kwargs):
    cfg = {"method": "download", "url": "https://repo.example.com/key.gpg", "dest": str(tmp_path / "example.gpg")}
    cfg.update(kwargs)
    return cfg


def test_key_download_then_unchanged(mng, served, tmp_path):
    served["https://repo.example.com/key.gpg"] = KEY
    cfg = key_cfg(tmp_path)

    first = mng.ensure_key(key_cfg=cfg, check_mode=False)
    second = mng.ensure_key(key_cfg=cfg, check_mode=False)

    assert first.changed is True and second.changed is False
    assert (tmp_path / "example.gpg").read_bytes() == KEY
    assert mode_of(cfg["dest"]) == 0o644
    assert os.listdir(mng._m.tmpdir) == []  # temp files cleaned up


def test_key_download_mode_drift_is_reported(mng, served, tmp_path):
    served["https://repo.example.com/key.gpg"] = KEY
    cfg = key_cfg(tmp_path)
    mng.ensure_key(key_cfg=cfg, check_mode=False)
    os.chmod(cfg["dest"], 0o600)

    assert mng.ensure_key(key_cfg=cfg, check_mode=False).changed is True
    assert mode_of(cfg["dest"]) == 0o644


def test_key_download_checksum_mismatch_fails(mng, served, tmp_path):
    served["https://repo.example.com/key.gpg"] = KEY
    with pytest.raises(Failed, match="Checksum mismatch"):
        mng.ensure_key(key_cfg=key_cfg(tmp_path, checksum="00" * 32), check_mode=False)
    assert not os.path.exists(tmp_path / "example.gpg")


def test_key_download_http_error_fails(mng, served, tmp_path):
    with pytest.raises(Failed, match="HTTP 404"):
        mng.ensure_key(key_cfg=key_cfg(tmp_path), check_mode=False)


def test_remove_key_download(mng, tmp_path):
    (tmp_path / "example.gpg").write_bytes(KEY)
    cfg = key_cfg(tmp_path)
    assert mng.remove_key(key_cfg=cfg, check_mode=True).changed is True
    assert os.path.exists(tmp_path / "example.gpg")
    assert mng.remove_key(key_cfg=cfg, check_mode=False).changed is True
    assert mng.remove_key(key_cfg=cfg, check_mode=False).changed is False


# --- key: deb ------------------------------------------------------------------------


def deb_cfg(tmp_path):
    return {"method": "deb", "url": "https://repo.example.com/keyring.deb", "deb_cache_path": str(tmp_path / "keyring.deb")}


def test_key_deb_installs_then_unchanged(mng, served, tmp_path):
    served["https://repo.example.com/keyring.deb"] = DEB
    cfg = deb_cfg(tmp_path)

    first = mng.ensure_key(key_cfg=cfg, check_mode=False)
    second = mng.ensure_key(key_cfg=cfg, check_mode=False)

    assert first.changed is True
    assert (first.package_name, first.package_version) == ("example-archive-keyring", "2024.1")
    assert first.key_path == "/usr/share/keyrings/example-archive-keyring.gpg"
    assert second.changed is False


def test_key_deb_check_mode_on_first_run(mng, served, tmp_path):
    """In check mode the .deb is not written, and the package fields used to be read from that
    missing file: dpkg-deb failed and the module aborted in check mode."""
    served["https://repo.example.com/keyring.deb"] = DEB
    cfg = deb_cfg(tmp_path)

    result = mng.ensure_key(key_cfg=cfg, check_mode=True)

    assert result.changed is True
    assert result.package_name == "example-archive-keyring"
    assert result.key_path == "/usr/share/keyrings/example-archive-keyring.gpg"
    assert not os.path.exists(cfg["deb_cache_path"])
    assert mng._m.installed == {}
    assert os.listdir(mng._m.tmpdir) == []


def test_key_deb_check_mode_when_up_to_date(mng, served, tmp_path):
    served["https://repo.example.com/keyring.deb"] = DEB
    cfg = deb_cfg(tmp_path)
    mng.ensure_key(key_cfg=cfg, check_mode=False)

    assert mng.ensure_key(key_cfg=cfg, check_mode=True).changed is False


# --- dpkg ownership / keyring paths inside a .deb ---------------------------------------


class OutputModule(AptModule):
    """Returns a fixed stdout for every command."""

    def __init__(self, tmpdir, out):
        super().__init__(tmpdir)
        self.out = out

    def run_command(self, cmd, check_rc=False, **kwargs):
        self.commands.append(cmd)
        return 0, self.out, ""


def test_dpkg_owner_skips_diversion_lines(tmp_path):
    """Real `dpkg-query -S /bin/sh` on Debian: the diversion lines came first and
    "diversion by dash from" was taken as the owning package."""
    out = ("diversion by dash from: /bin/sh\n"
           "diversion by dash to: /bin/sh.distrib\n"
           "dash: /bin/sh\n")
    mng = Deb822RepoManager(OutputModule(tmp_path, out))
    assert mng._dpkg_owns_path("/bin/sh") == "dash"


def test_dpkg_owner_with_architecture(tmp_path):
    out = "debsuryorg-archive-keyring:amd64: /usr/share/keyrings/debsuryorg-archive-keyring.gpg\n"
    mng = Deb822RepoManager(OutputModule(tmp_path, out))
    assert mng._dpkg_owns_path("/usr/share/keyrings/x.gpg") == "debsuryorg-archive-keyring:amd64"


def test_keyring_in_deb_may_be_armored(tmp_path):
    """Only *.gpg was found; packages shipping an armored *.asc keyring failed."""
    out = "-rw-r--r-- root/root 3000 2024-01-01 00:00 ./usr/share/keyrings/example-archive-keyring.asc\n"
    mng = Deb822RepoManager(OutputModule(tmp_path, out))
    assert mng._find_keyring_path_in_deb("x.deb") == "/usr/share/keyrings/example-archive-keyring.asc"


def test_keyring_in_deb_prefers_gpg(tmp_path):
    out = ("-rw-r--r-- root/root 3000 2024-01-01 00:00 ./usr/share/keyrings/example.asc\n"
           "-rw-r--r-- root/root 1200 2024-01-01 00:00 ./usr/share/keyrings/example.gpg\n")
    mng = Deb822RepoManager(OutputModule(tmp_path, out))
    assert mng._find_keyring_path_in_deb("x.deb") == "/usr/share/keyrings/example.gpg"


def test_missing_tool_is_reported(tmp_path):
    """apt-get & co. were called by name: a missing tool ended in a raw "No such file or directory"."""
    module = AptModule(tmp_path)
    module.get_bin_path = lambda name, required=False: module.fail_json(msg=f"Failed to find required executable \"{name}\"")
    with pytest.raises(Failed, match="dpkg-query"):
        Deb822RepoManager(module)._dpkg_owns_path("/etc/apt/keyrings/x.gpg")
