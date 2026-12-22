import subprocess

import numpy as np
import pytest

from PIL import Image

from konnect_edit import audio, cli, effects, media, pipeline, render, style, timeline, typeset
from konnect_edit.ffmpeg import ffmpeg_exe


@pytest.fixture(scope="module")
def renderer():
    return render.Renderer(108, 192, 30, [], style.Copy(date="21.12", venue="PERM"), seed=3)


def test_every_cut_kind_renders_valid_frames(renderer):
    beats = np.arange(0, 10, 0.4348)
    energy = np.clip(np.linspace(0.1, 1.3, len(beats)), 0, 1)
    cuts = timeline.build(beats, energy, 10.0, 30, card_seconds=1.5)
    assert {"photo", "text", "strobe", "card"} <= {c.kind for c in cuts}
    for cut in cuts:
        for i in sorted({0, cut.length // 2, cut.length - 1}):
            frame = renderer.frame(cut, i)
            assert frame.shape == (192, 108, 3)
            assert frame.dtype == np.uint8


def test_text_layouts_fill_the_frame():
    rng = np.random.default_rng(1)
    for layout in ("stack", "mix", "vertical", "card"):
        img = typeset.compose(layout, 216, 384, ["KONNECT", "ШАЙНИ"], style.Copy(date="21.12"), style.PAIRS[2], rng)
        assert img.size == (216, 384)
        assert len({img.getpixel((x, y)) for x in range(0, 216, 9) for y in range(0, 384, 9)}) > 1


def test_flash_frames_use_the_palette(renderer):
    cut = timeline.Cut(0, 6, "text", 0, "bw", "stack", False, 11, False, 2, 1)
    frame = renderer.frame(cut, 0)
    assert abs(int(frame[..., 0].mean()) - style.FLASH[1][0]) < 12
    assert frame[..., 1].mean() < 40


def test_selftest_renders_a_video():
    assert cli.selftest() == 0


def test_videos_play_as_moving_shots(tmp_path):
    video = tmp_path / "clip.mp4"
    subprocess.run(
        [ffmpeg_exe(), "-v", "error", "-f", "lavfi", "-i", "testsrc=size=160x284:rate=30:duration=2", str(video)],
        check=True,
    )
    items = media.collect(tmp_path)
    assert [type(item) for item in items] == [media.Clip]
    assert abs(items[0].duration - 2.0) < 0.2
    clip_renderer = render.Renderer(108, 192, 30, items, style.Copy(), seed=3)
    cut = timeline.Cut(0, 20, "photo", 0, "bw", "stack", False, 11, False, 0, 0)
    clip_renderer.frame(cut, 0)
    shot = clip_renderer.bases[("photo", False)]
    assert len(shot.frames) == 20
    assert shot.frames[0].tobytes() != shot.frames[-1].tobytes()


def test_poster_replaces_the_end_card(tmp_path):
    poster = tmp_path / "afisha.png"
    Image.new("RGB", (200, 200), (255, 255, 0)).save(poster)
    items, found = pipeline.split_poster(media.collect(tmp_path), None)
    assert items == [] and found == poster
    renderer = render.Renderer(108, 192, 30, items, style.Copy(), poster=found)
    cut = timeline.Cut(0, 90, "card", 0, "bw", "card", False, 11, False, 0, 0)
    renderer.frame(cut, 0)
    red, _, blue = renderer.frame(cut, 75)[96, 54]
    assert red > 200 and blue < 60


def test_artists_are_split_into_separate_lines():
    copy = style.Copy(artist="Шайни, Flocka + 2 secret guests")
    assert copy.artists() == ["Шайни", "Flocka", "+ 2 secret guests"]


@pytest.mark.parametrize("entrance", style.ENTRANCES)
def test_poster_entrance_is_animated(tmp_path, entrance):
    poster = tmp_path / "afisha.png"
    Image.new("RGB", (108, 192), (255, 255, 0)).save(poster)
    renderer = render.Renderer(108, 192, 30, [], style.Copy(), poster=poster, entrance=entrance)
    cut = timeline.Cut(0, 90, "card", 0, "bw", "card", False, 11, False, 0, 0)
    renderer.frame(cut, 0)
    assert np.abs(renderer.frame(cut, 3).astype(int) - renderer.frame(cut, 75)).mean() > 20


def test_hook_frames_show_a_title_word(renderer):
    words = []
    for k in range(3):
        cut = timeline.Cut(0, 10, "hook", k, "bw", "giant", False, 11, False, 0, 0, k)
        frame = renderer.frame(cut, 5)
        assert frame.std(axis=(0, 1)).max() > 40
        words.append(frame.tobytes())
    assert len(set(words)) == 3


def test_strobe_frames_keep_type_on_screen(renderer):
    cut = timeline.Cut(0, 8, "strobe", 0, "bw", "stack", False, 11, True, 0, 0)
    frames = [renderer.frame(cut, i) for i in range(cut.length)]
    assert all(frame.std(axis=(0, 1)).max() > 40 for frame in frames)


def test_batch_gives_every_video_its_own_seed_and_file(tmp_path):
    job = pipeline.Options(track=tmp_path / "a.mp3", output=tmp_path / "a.mp4")
    seen = []
    for options in pipeline.batch([job], count=3, seed=10):
        options.output.write_bytes(b"x")
        seen.append((options.seed, options.output.name))
    assert seen == [(10, "a.mp4"), (11, "a-2.mp4"), (12, "a-3.mp4")]


def audio_streams(path):
    proc = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(path)], capture_output=True)
    return proc.stderr.decode(errors="replace").count("Audio:")


@pytest.mark.parametrize("mute", [False, True])
def test_mute_leaves_the_audio_out_of_the_file(tmp_path, mute):
    track = tmp_path / "click.wav"
    audio.write_wav(track, audio.click_track(138, 8.0), audio.SAMPLE_RATE)
    options = pipeline.Options(track=track, output=tmp_path / "out.mp4", width=108, fps=24, start=0.0,
                               length=5.0, card=1.0, mute=mute, log=lambda *_: None)
    pipeline.make_edit(options)
    assert audio_streams(options.output) == (0 if mute else 1)
    assert options.output.with_suffix(".txt").read_text(encoding="utf-8").startswith("KONNECT, ПЕРМЬ, 22.01")


def test_caption_has_hashtags_for_the_event():
    copy = style.Copy(artist="Шайни, Flocka + 2 secret guests")
    assert copy.hashtags() == "#пермь #konnect #шайни #flocka #концерт #live"


@pytest.mark.parametrize("layout", ["stack", "vertical", "giant"])
def test_type_keeps_moving_inside_a_cut(renderer, layout):
    cut = timeline.Cut(0, 12, "text", 0, "bw", layout, False, 10, False, 0, 0)
    early = renderer.frame(cut, 3).astype(int)
    late = renderer.frame(cut, 5).astype(int)
    assert np.abs(early - late).mean() > 8


def test_effects_keep_the_frame_shape_and_change_it():
    rng = np.random.default_rng(1)
    arr = rng.integers(0, 256, (192, 108, 3), dtype=np.uint8)
    img = Image.fromarray(arr)
    results = [
        effects.rgb_shift(arr, 5), effects.wave(arr, 9, 1.0), effects.slices(arr, rng, 1.0),
        effects.mirror(arr, 2), effects.halftone(arr, 6, style.RED, style.BLACK),
        effects.xerox(arr, style.BLACK, style.WHITE, 105), effects.echo(img, 0.1),
        np.asarray(effects.spin(img, 9)), effects.pixelate(arr, 7), effects.bloom(arr),
        effects.scanlines(arr, 1),
    ]
    for result in results:
        assert result.shape == arr.shape and result.dtype == np.uint8
        assert (result != arr).any()


@pytest.mark.parametrize("seed", [(look << 3) | (hit << 7) for look in range(7) for hit in range(5)])
def test_every_effect_combination_renders(renderer, seed):
    cut = timeline.Cut(0, 14, "photo", 0, "red", "stack", True, seed, True, 1, 0)
    for i in (1, 4, 8):
        assert renderer.frame(cut, i).shape == (192, 108, 3)
