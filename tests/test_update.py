import io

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
    monkeypatch.setattr(update, "latest", lambda timeout=5: ("v1.0.5", {"konnect-edit-linux-x64": "https://x/bin"}))
    monkeypatch.setattr(update, "VERSION", "1.0.3")
    assert update.available() == ("v1.0.5", "https://x/bin")
    monkeypatch.setattr(update, "VERSION", "1.0.5")
    assert update.available() is None


def test_available_is_skipped_without_repository(monkeypatch):
    monkeypatch.setattr(update, "REPOSITORY", "")
    assert update.available() is None


def test_install_replaces_the_running_binary(tmp_path, monkeypatch):
    target = tmp_path / "konnect-edit"
    target.write_bytes(b"old")
    monkeypatch.setattr(update.sys, "executable", str(target))
    monkeypatch.setattr(update.urllib.request, "urlopen", lambda *a, **k: FakeResponse(b"new-binary"))
    update.install("https://example.com/bin")
    assert target.read_bytes() == b"new-binary"
    assert not (tmp_path / "konnect-edit.new").exists()
