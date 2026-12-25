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


def test_excerpt_cuts_the_window_and_fades_the_edges():
    stereo = audio.click_track(120, 6.0)
    out = audio.excerpt(stereo, audio.SAMPLE_RATE, 1.0, 5.0)
    assert out.shape == (4 * audio.SAMPLE_RATE, 2)
    assert abs(out[0]).max() == 0 and abs(out[-1]).max() == 0
    assert out.dtype == np.float32


def test_find_drop_locates_loud_entry():
    sr = audio.ANALYSIS_RATE
    quiet = 0.05 * np.random.default_rng(0).standard_normal(sr * 12)
    loud = 0.5 * np.random.default_rng(1).standard_normal(sr * 10)
    mono = np.concatenate([quiet, loud]).astype(np.float32)
    assert abs(audio.find_drop(mono, sr) - 12.0) < 0.6


def test_excerpt_lifts_a_quiet_intro_and_keeps_peaks_below_full_scale():
    rate = audio.SAMPLE_RATE
    tone = np.sin(np.arange(4 * rate) * 2 * np.pi * 220 / rate).astype(np.float32)
    tone[: 2 * rate] *= 0.08
    tone[2 * rate :] *= 1.1
    out = audio.excerpt(np.stack([tone, tone], axis=1), rate, 0.0, 4.0)
    quiet = np.sqrt((out[rate // 2 : rate] ** 2).mean())
    loud = np.sqrt((out[int(2.5 * rate) : 3 * rate] ** 2).mean())
    assert quiet > 0.12
    assert loud > quiet
    assert np.abs(out).max() <= 0.76
