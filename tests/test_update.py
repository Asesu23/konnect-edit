import hashlib
import io

import pytest

from konnect_edit import update


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def test_parse_handles_tags_and_dev_versions():
    assert update.parse("v1.0.12") == (1, 0, 12)
    assert update.parse("0.0.0-dev") == (0, 0, 0)
    assert update.parse("v1.0.12") > update.parse("v1.0.9")


def test_available_returns_asset_only_for_newer_release(monkeypatch):
    monkeypatch.setattr(update, "REPOSITORY", "someone/konnect-edit")
    monkeypatch.setattr(update, "asset_name", lambda: "konnect-edit-linux-x64")
    monkeypatch.setattr(update, "latest", lambda timeout=5: ("v1.0.5", {"konnect-edit-linux-x64": "https://x/bin", "SHA256SUMS.txt": "https://x/sums"}))
    monkeypatch.setattr(update, "VERSION", "1.0.3")
    assert update.available() == ("v1.0.5", "https://x/bin", "https://x/sums")
    monkeypatch.setattr(update, "VERSION", "1.0.5")
    assert update.available() is None


def test_available_is_skipped_without_repository(monkeypatch):
    monkeypatch.setattr(update, "REPOSITORY", "")
    assert update.available() is None


def fake_binary(tmp_path, monkeypatch, payload):
    target = tmp_path / "konnect-edit"
    target.write_bytes(b"old")
    monkeypatch.setattr(update.sys, "executable", str(target))
    monkeypatch.setattr(update, "fetch", lambda url, timeout: FakeResponse(payload))
    return target


def test_install_replaces_the_running_binary(tmp_path, monkeypatch):
    target = fake_binary(tmp_path, monkeypatch, b"new-binary")
    update.install("https://example.com/bin", hashlib.sha256(b"new-binary").hexdigest())
    assert target.read_bytes() == b"new-binary"
    assert not (tmp_path / "konnect-edit.new").exists()


def test_install_keeps_the_old_binary_on_checksum_mismatch(tmp_path, monkeypatch):
    target = fake_binary(tmp_path, monkeypatch, b"trunc")
    with pytest.raises(OSError):
        update.install("https://example.com/bin", hashlib.sha256(b"new-binary").hexdigest())
    assert target.read_bytes() == b"old"
    assert not (tmp_path / "konnect-edit.new").exists()


def test_expected_digest_picks_the_matching_line(monkeypatch):
    sums = b"aaa  konnect-edit-linux-x64\nBBB *konnect-edit-windows-x64.exe\n"
    monkeypatch.setattr(update, "fetch", lambda url, timeout: FakeResponse(sums))
    assert update.expected_digest("https://x/sums", "konnect-edit-windows-x64.exe") == "bbb"
    with pytest.raises(OSError):
        update.expected_digest("https://x/sums", "konnect-edit-macos-arm64")


def test_auto_update_is_skipped_from_source(monkeypatch):
    monkeypatch.setattr(update, "available", lambda timeout=5: pytest.fail("network was used"))
    assert update.auto() is False


def test_auto_update_survives_network_errors(monkeypatch):
    def offline(timeout=5):
        raise OSError("offline")

    monkeypatch.setattr(update, "frozen", lambda: True)
    monkeypatch.setattr(update, "REPOSITORY", "someone/konnect-edit")
    monkeypatch.setattr(update, "available", offline)
    monkeypatch.delenv(update.SKIP_VAR, raising=False)
    assert update.auto(log=lambda *_: None) is False
