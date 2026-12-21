import numpy as np
import pytest

from konnect_edit import cli, render, style, timeline, typeset


@pytest.fixture(scope="module")
def renderer():
    return render.Renderer(108, 192, 30, [], style.Copy(date="21.12", venue="PERM"), seed=3)


def test_every_cut_kind_renders_valid_frames(renderer):
    beats = np.arange(0, 10, 0.4348)
    energy = np.clip(np.linspace(0.1, 1.3, len(beats)), 0, 1)
    cuts = timeline.build(beats, energy, 10.0, 30, slow_start=6.0, card_seconds=1.5)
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
    cut = timeline.Cut(0, 6, "text", 0, "bw", "stack", False, 11, False, False, 2, 1)
    frame = renderer.frame(cut, 0)
    assert abs(int(frame[..., 0].mean()) - style.FLASH[1][0]) < 12
    assert frame[..., 1].mean() < 40


def test_selftest_renders_a_video():
    assert cli.selftest() == 0
