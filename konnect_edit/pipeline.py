import random
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from . import audio, media, render, style, timeline


@dataclass
class Options:
    track: Path
    output: Path
    photos: Path = None
    poster: Path = None
    width: int = 1080
    fps: int = 30
    start: float = None
    length: float = 24.0
    pre_drop: float = 4.0
    bpm: float = None
    beat_offset: float = 0.0
    slow: bool = False
    slow_at: float = None
    slow_length: float = 4.0
    slow_to: float = 0.3
    slow_ramp: float = 2.0
    card: float = 4.0
    max_div: int = 4
    strobe: bool = True
    seed: int = 7
    copy: style.Copy = field(default_factory=style.Copy)
    log: callable = print


POSTER_NAMES = {"poster", "afisha", "афиша"}


def split_poster(items, poster):
    named = [p for p in items if not isinstance(p, media.Clip) and p.stem.lower() in POSTER_NAMES]
    poster = poster or (named[0] if named else None)
    return [p for p in items if p not in named and p != poster], poster


def free_path(path):
    candidate, number = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}-{number}{path.suffix}")
        number += 1
    return candidate


def batch(jobs, count=1, seed=None):
    if seed is None:
        seed = random.randrange(1 << 20)
    for number, job in enumerate(job for job in jobs for _ in range(count)):
        yield replace(job, seed=seed + number, output=free_path(job.output))


def frame_size(width):
    width = max(2, int(width) // 2 * 2)
    height = int(round(width * 16 / 9 / 2)) * 2
    return width, height


def analyse(opt, stereo):
    mono, rate = audio.to_mono(stereo, audio.SAMPLE_RATE)
    env = audio.onset_envelope(mono, rate)
    frame_rate = rate / audio.HOP
    if opt.bpm:
        grid = audio.fit_grid(env, frame_rate, opt.bpm, span=0.004, steps=9)
    else:
        grid = audio.fit_grid(env, frame_rate, audio.estimate_tempo(env, frame_rate))
    if opt.beat_offset:
        grid = grid.shifted(opt.beat_offset)
    return mono, rate, env, frame_rate, grid


def plan_window(opt, mono, rate, env, frame_rate, grid, total):
    if opt.start is not None:
        start = max(0.0, float(opt.start))
    else:
        drop = audio.snap_to_onset(env, frame_rate, audio.find_drop(mono, rate) + 0.35, 0.6)
        bars = max(1, round(opt.pre_drop / (4 * grid.period)))
        start = max(0.0, grid.nearest(drop) - bars * 4 * grid.period)
    start = grid.nearest(start)
    if start < 0:
        start += grid.period
    end = min(total, start + opt.length)
    slow_from = None
    if opt.slow and opt.slow_to < 0.999:
        slow_from = opt.slow_at if opt.slow_at is not None else end - opt.slow_length
        slow_from = grid.nearest(min(max(slow_from, start + grid.period), end - grid.period))
    return start, end, slow_from


def make_edit(opt):
    log = opt.log
    width, height = frame_size(opt.width)
    stereo = audio.decode(opt.track)
    total = len(stereo) / audio.SAMPLE_RATE
    mono, rate, env, frame_rate, grid = analyse(opt, stereo)
    start, end, slow_from = plan_window(opt, mono, rate, env, frame_rate, grid, total)
    log(f"tempo {grid.bpm:.2f} BPM, window {start:.2f}s to {end:.2f}s of {total:.1f}s")

    tmap = audio.TimeMap(start, end, audio.SAMPLE_RATE, slow_from, opt.slow_to, opt.slow_ramp)
    beats_src = grid.beats(start - 1e-3, end)
    energies = audio.beat_energy(mono, rate, beats_src, grid.period)
    beats_out = np.maximum(tmap.output_time(beats_src), 0.0)
    look = style.LOOKS[opt.seed % len(style.LOOKS)]
    motion = style.MOTIONS[opt.seed % len(style.MOTIONS)]
    entrance = style.ENTRANCES[opt.seed // 2 % len(style.ENTRANCES)]
    cuts = timeline.build(
        beats_out, energies, tmap.duration, opt.fps,
        slow_start=tmap.slow_out_start, card_seconds=opt.card, seed=opt.seed,
        max_div=opt.max_div, strobe=opt.strobe,
        tints=look.tints, pairs=look.pairs, text_layouts=look.layouts,
    )
    frames = cuts[-1].end
    log(f"seed {opt.seed}, {look.name} look, {motion} motion, {entrance} poster entrance")
    slow_note = f", slowdown from {slow_from:.2f}s to x{opt.slow_to}" if slow_from is not None else ""
    log(f"{len(cuts)} cuts, {frames} frames, {tmap.duration:.1f}s{slow_note}")

    opt.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="konnect_") as work:
        photos, poster = split_poster(media.collect(opt.photos), opt.poster)
        if poster:
            log(f"poster for the end card: {poster.name}")
        if photos:
            videos = sum(isinstance(item, media.Clip) for item in photos)
            log(f"{len(photos) - videos} photos and {videos} videos found")
        else:
            log("no media found, using generated flash frames (put photos or videos into the media folder)")
        wav = Path(work) / "track.wav"
        audio.write_wav(wav, tmap.render(stereo), audio.SAMPLE_RATE)
        renderer = render.Renderer(width, height, opt.fps, photos, opt.copy, opt.seed, poster, motion, entrance,
                                   style.MAGENTA if look.name == "neon" else style.RED)
        encoder = render.Encoder(opt.output, width, height, opt.fps, wav)
        done, step = 0, max(1, frames // 10)
        try:
            for cut in cuts:
                for i in range(cut.length):
                    encoder.write(renderer.frame(cut, i))
                    done += 1
                    if done % step == 0:
                        log(f"{100 * done // frames}%")
        finally:
            encoder.close()
    log(f"saved {opt.output}")
    return opt.output
