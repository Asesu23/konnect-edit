import numpy as np

from konnect_edit import audio


def analyse(bpm, offset, seconds=30):
    stereo = audio.click_track(bpm, seconds, offset=offset)
    mono, rate = audio.to_mono(stereo, audio.SAMPLE_RATE)
    env = audio.onset_envelope(mono, rate)
    frame_rate = rate / audio.HOP
    return audio.fit_grid(env, frame_rate, audio.estimate_tempo(env, frame_rate))


def test_detects_tempo_and_phase():
    for bpm, offset in [(128, 0.2), (140, 0.05), (110, 0.31)]:
        grid = analyse(bpm, offset)
        assert abs(grid.bpm - bpm) < 0.6
        error = (grid.origin - offset + grid.period / 2) % grid.period - grid.period / 2
        assert abs(error) < 0.025


def test_grid_beats_and_nearest():
    grid = audio.BeatGrid(120.0, 0.1)
    beats = grid.beats(1.0, 3.0)
    assert np.allclose(np.diff(beats), 0.5)
    assert beats[0] >= 1.0 - 1e-6
    assert abs(grid.nearest(1.62) - 1.6) < 1e-9


def test_time_map_without_slowdown_is_identity():
    tmap = audio.TimeMap(2.0, 7.0, audio.SAMPLE_RATE)
    assert abs(tmap.duration - 5.0) < 1e-3
    assert np.allclose(tmap.output_time(np.array([2.0, 4.5])), [0.0, 2.5], atol=1e-3)


def test_time_map_slowdown_stretches_and_stays_monotonic():
    tmap = audio.TimeMap(0.0, 10.0, audio.SAMPLE_RATE, slow_from=6.0, slow_to=0.5, ramp=1.0)
    assert tmap.duration > 10.0 + 2.0
    assert np.all(np.diff(tmap.src) > 0)
    tail_speed = (tmap.src[-1] - tmap.src[-1 - audio.SAMPLE_RATE // 10]) * 10
    assert abs(tail_speed - 0.5) < 0.02
    assert abs(tmap.slow_out_start - 6.0) < 1e-9
    out = tmap.output_time(np.array([5.0, 6.0, 8.0, 9.5]))
    assert np.all(np.diff(out) > 0)
    assert abs(out[1] - 6.0) < 1e-2


def test_render_matches_map_length_and_fades():
    stereo = audio.click_track(120, 6.0)
    tmap = audio.TimeMap(0.0, 5.0, audio.SAMPLE_RATE, slow_from=3.0, slow_to=0.4, ramp=1.0)
    out = tmap.render(stereo)
    assert out.shape == (len(tmap.src), 2)
    assert abs(out[-1]).max() < 1e-3
    assert out.dtype == np.float32


def test_find_drop_locates_loud_entry():
    sr = audio.ANALYSIS_RATE
    quiet = 0.05 * np.random.default_rng(0).standard_normal(sr * 12)
    loud = 0.5 * np.random.default_rng(1).standard_normal(sr * 10)
    mono = np.concatenate([quiet, loud]).astype(np.float32)
    assert abs(audio.find_drop(mono, sr) - 12.0) < 0.6
