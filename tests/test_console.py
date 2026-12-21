from pathlib import Path

from konnect_edit import cli, console


def answers(monkeypatch, *values):
    replies = iter(values)
    monkeypatch.setattr("builtins.input", lambda *_: next(replies))


def test_clean_path_strips_drag_and_drop_quoting():
    assert console.clean_path('  "my track.mp3" ') == Path("my track.mp3")
    assert console.clean_path("& 'my track.mp3'") == Path("my track.mp3")
    assert console.clean_path("   ") is None


def test_wizard_asks_again_until_the_track_exists(tmp_path, monkeypatch):
    track = tmp_path / "track.mp3"
    track.write_bytes(b"x")
    answers(monkeypatch, str(tmp_path / "nope.mp3"), f'"{track}"', "", "21.12", "")
    args = cli.build_parser().parse_args(console.ask_render_args("1.0.0"))
    assert args.track == track
    assert args.date == "21.12"
    assert args.venue == ""


def test_wizard_quits_on_empty_track(monkeypatch):
    answers(monkeypatch, "")
    assert console.ask_render_args("1.0.0") is None


def test_wizard_writes_the_video_next_to_the_track(tmp_path, monkeypatch):
    track = tmp_path / "track.mp3"
    track.write_bytes(b"x")
    (tmp_path / "media").mkdir()
    seen = []
    monkeypatch.setattr(console, "interactive", lambda: True)
    monkeypatch.setattr(cli, "make_edit", seen.append)
    answers(monkeypatch, str(track), "", "", "")
    assert cli.main([]) == 0
    assert seen[0].output == tmp_path / "output" / "track.mp4"
    assert seen[0].photos == tmp_path / "media"


def test_window_stays_open_after_a_crash(tmp_path, monkeypatch, capsys):
    track = tmp_path / "track.mp3"
    track.write_bytes(b"x")
    paused = []

    def broken(options):
        raise PermissionError("output is locked")

    monkeypatch.setattr(console, "own_console", lambda: True)
    monkeypatch.setattr(console, "pause", lambda: paused.append(True))
    monkeypatch.setattr(cli, "make_edit", broken)
    assert cli.main([str(track)]) == 1
    assert paused
    assert "output is locked" in capsys.readouterr().err


def test_update_runs_only_before_rendering():
    assert cli.wants_update([])
    assert cli.wants_update(["track.mp3"])
    for argv in (["selftest"], ["update"], ["--version"], ["render", "--help"], ["track.mp3", "--no-update-check"]):
        assert not cli.wants_update(argv)
