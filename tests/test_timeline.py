import numpy as np
import pytest

from konnect_edit import style, timeline


def build(seed=7, card=2.0, strobe=True):
    beats = np.arange(0, 11.5, 0.4348)
    energy = np.clip(np.linspace(0.1, 1.3, len(beats)), 0, 1)
    return timeline.build(beats, energy, 12.0, 30, card_seconds=card, seed=seed, strobe=strobe)


def build_args():
    beats = np.arange(0, 11.5, 0.4348)
    energy = np.clip(np.linspace(0.1, 1.3, len(beats)), 0, 1)
    return beats, energy, 12.0, 30


def test_cuts_cover_every_frame_without_gaps():
    cuts = build()
    assert cuts[0].start == 0
    assert cuts[-1].end == 360
    assert all(a.end == b.start for a, b in zip(cuts, cuts[1:]))


def test_cuts_are_never_shorter_than_two_frames():
    assert min(c.length for c in build()) >= 2


def test_same_seed_is_deterministic_and_other_seed_differs():
    assert build(7) == build(7)
    assert build(7) != build(8)


def test_card_closes_the_video():
    cuts = build()
    assert cuts[-1].kind == "card"
    card_frames = sum(c.length for c in cuts if c.kind == "card")
    assert abs(card_frames - 60) <= 14


def test_media_and_type_alternate_and_media_holds_longer():
    cuts = [c for c in timeline.build(*build_args(), card_seconds=2.0, strobe=False) if c.kind in ("photo", "text")]
    assert all(a.kind != b.kind for a, b in zip(cuts, cuts[1:]))
    share = sum(c.length for c in cuts if c.kind == "photo") / sum(c.length for c in cuts)
    assert share > 0.6


def test_no_strobe_option_removes_strobe_cuts():
    assert all(c.kind != "strobe" for c in build(strobe=False))
    assert any(c.kind == "strobe" for c in build(strobe=True))


def test_divisions_scale_with_energy():
    assert timeline.divisions(0.1, 0, 4) == 2
    assert timeline.divisions(0.9, 0, 4) == 2
    assert timeline.divisions(0.9, 3, 4) == 4
    assert timeline.divisions(0.9, 3, 3) == 2
    assert timeline.divisions(0.9, 3, 1) == 1


def test_strobe_only_takes_the_end_of_a_beat():
    cuts = build(card=0)
    share = sum(c.length for c in cuts if c.kind == "strobe") / cuts[-1].end
    assert 0 < share < 0.2


def test_video_opens_with_the_title_words_on_the_first_beats():
    cuts = build()
    hook = [c for c in cuts if c.kind == "hook"]
    assert cuts[0].kind == "hook" and cuts[0].start == 0 and cuts[0].flash == 0
    assert [c.word for c in hook] == [0, 1, 2]
    assert all(c.length >= 5 for c in hook)
    assert sum(c.length for c in hook) >= 20


def test_hook_can_be_disabled():
    assert all(c.kind != "hook" for c in timeline.build(*build_args(), hook=0))


@pytest.mark.parametrize("seed", [3, 4, 5])
def test_every_look_alternates_media_and_type(seed):
    look = style.look_for(seed)
    cuts = [c for c in timeline.build(*build_args(), card_seconds=2.0, seed=seed, strobe=False)
            if c.kind in ("photo", "text")]
    assert all(a.kind != b.kind for a, b in zip(cuts, cuts[1:]))
    assert cuts[0].kind == ("text" if look.text_first else "photo")
    assert {c.pair for c in cuts if c.kind == "text"} <= set(look.pairs)
    share = sum(c.length for c in cuts if c.kind == "photo") / sum(c.length for c in cuts)
    assert share > 0.6
