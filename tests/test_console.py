from konnect_edit import cli, console


def test_no_arguments_open_the_window(monkeypatch):
    opened = []
    monkeypatch.setattr(cli, "open_window", lambda argv, owns: opened.append(argv) or 0)
    assert cli.main([]) == 0
    assert opened == [[]]


def test_dropped_file_opens_the_window_only_on_double_click(tmp_path):
    track = tmp_path / "track.mp3"
    track.write_bytes(b"x")
    assert cli.wants_window([str(track)], True)
    assert not cli.wants_window([str(track)], False)


def test_window_stays_open_after_a_crash(tmp_path, monkeypatch, capsys):
    track = tmp_path / "track.mp3"
    track.write_bytes(b"x")
    paused = []

    def broken(options):
        raise PermissionError("output is locked")

    monkeypatch.setattr(console, "own_console", lambda: True)
    monkeypatch.setattr(console, "pause", lambda: paused.append(True))
    monkeypatch.setattr(cli, "make_edit", broken)
    assert cli.main(["render", str(track)]) == 1
    assert paused
    assert "output is locked" in capsys.readouterr().err


def test_update_runs_only_before_rendering():
    assert cli.wants_update([])
    assert cli.wants_update(["track.mp3"])
    for argv in (["selftest"], ["update"], ["--version"], ["render", "--help"], ["track.mp3", "--no-update-check"]):
        assert not cli.wants_update(argv)
