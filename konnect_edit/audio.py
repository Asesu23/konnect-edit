import subprocess
import wave
from dataclasses import dataclass

import numpy as np

from .ffmpeg import ffmpeg_exe

SAMPLE_RATE = 44100
ANALYSIS_RATE = 22050
FFT_SIZE = 1024
HOP = 256
ONSET_LATENCY = 0.010


def decode(path, sr=SAMPLE_RATE):
    cmd = [ffmpeg_exe(), "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(sr), "-"]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0 or not proc.stdout:
        message = proc.stderr.decode(errors="replace").strip()
        raise RuntimeError(message or f"could not decode audio from {path}")
    data = np.frombuffer(proc.stdout, dtype=np.float32)
    return data[: len(data) // 2 * 2].reshape(-1, 2).copy()


def to_mono(stereo, sr):
    down = max(1, sr // ANALYSIS_RATE)
    n = len(stereo) // down * down
    mono = stereo[:n].mean(axis=1).reshape(-1, down).mean(axis=1)
    return mono.astype(np.float32), sr / down


def smooth(x, width):
    width = max(1, int(width))
    if width == 1:
        return x.copy()
    kernel = np.ones(width, dtype=np.float64) / width
    return np.convolve(x, kernel, mode="same")


def onset_envelope(mono, rate):
    n_frames = 1 + (len(mono) - FFT_SIZE) // HOP
    if n_frames < 16:
        raise ValueError("audio is too short to analyse")
    window = np.hanning(FFT_SIZE).astype(np.float32)
    mags = np.empty((n_frames, FFT_SIZE // 2 + 1), dtype=np.float32)
    base = np.arange(FFT_SIZE)[None, :]
    for s in range(0, n_frames, 1024):
        e = min(n_frames, s + 1024)
        idx = base + HOP * np.arange(s, e)[:, None]
        mags[s:e] = np.abs(np.fft.rfft(mono[idx] * window, axis=1))
    log = np.log1p(100.0 * mags)
    flux = np.maximum(log[1:] - log[:-1], 0.0)
    full = flux.sum(axis=1)
    low = flux[:, :16].sum(axis=1)
    env = full / (full.max() + 1e-9) + 1.5 * low / (low.max() + 1e-9)
    env = np.concatenate([[0.0], env])
    env = np.maximum(env - smooth(env, rate / HOP * 0.5), 0.0)
    return env / (env.max() + 1e-9)


def estimate_tempo(env, frame_rate, low=85.0, high=190.0, prior=135.0):
    n = len(env)
    x = env - env.mean()
    size = 1 << (2 * n - 1).bit_length()
    spec = np.fft.rfft(x, size)
    ac = np.fft.irfft(spec * np.conj(spec))[:n]
    ac = ac / (ac[0] + 1e-9)
    lags = np.arange(2, n)
    bpms = 60.0 * frame_rate / lags
    keep = (bpms >= low) & (bpms <= high)
    cand = lags[keep]
    cand_bpm = bpms[keep]
    score = ac[cand] + 0.5 * ac[np.minimum(cand * 2, n - 1)]
    score = score * np.exp(-0.5 * (np.log2(cand_bpm / prior) / 0.45) ** 2)
    best = int(cand[int(np.argmax(score))])
    a, b, c = ac[best - 1], ac[best], ac[min(best + 1, n - 1)]
    denom = a - 2 * b + c
    shift = 0.5 * (a - c) / denom if abs(denom) > 1e-12 else 0.0
    return 60.0 * frame_rate / (best + float(np.clip(shift, -0.5, 0.5)))


@dataclass(frozen=True)
class BeatGrid:
    bpm: float
    origin: float

    @property
    def period(self):
        return 60.0 / self.bpm

    def shifted(self, seconds):
        return BeatGrid(self.bpm, self.origin + seconds)

    def beats(self, start, end):
        k0 = int(np.ceil((start - self.origin) / self.period - 1e-9))
        k1 = int(np.ceil((end - self.origin) / self.period - 1e-9))
        return self.origin + np.arange(k0, k1) * self.period

    def nearest(self, t):
        k = round((t - self.origin) / self.period)
        return self.origin + k * self.period


def _scan(guide, frame_rate, bpms, offset_step):
    n = len(guide)
    xs = np.arange(n)
    best = (-1.0, float(bpms[0]), 0.0)
    for candidate in bpms:
        period = 60.0 * frame_rate / candidate
        offsets = np.arange(0.0, period, offset_step)
        k = np.arange(int((n - 1) / period) + 1)
        pos = offsets[:, None] + k[None, :] * period
        valid = pos <= n - 1
        vals = np.interp(np.minimum(pos, n - 1), xs, guide) * valid
        scores = vals.sum(axis=1) / np.maximum(valid.sum(axis=1), 1)
        i = int(np.argmax(scores))
        if scores[i] > best[0]:
            best = (float(scores[i]), float(candidate), float(offsets[i]))
    return best


def fit_grid(env, frame_rate, bpm, span=0.03, steps=61):
    guide = smooth(env, 3)
    if span > 0:
        coarse = np.linspace(bpm * (1 - span), bpm * (1 + span), steps)
        _, bpm, _ = _scan(guide, frame_rate, coarse, 0.5)
        fine_span = span * 2.0 / (steps - 1) * 1.5
        bpm_list = np.linspace(bpm * (1 - fine_span), bpm * (1 + fine_span), 61)
    else:
        bpm_list = np.array([bpm])
    _, bpm, offset = _scan(guide, frame_rate, bpm_list, 0.25)
    origin = offset / frame_rate + FFT_SIZE / 2 / (frame_rate * HOP) + ONSET_LATENCY
    return BeatGrid(bpm, origin)


def snap_to_onset(env, frame_rate, t, radius):
    lo = max(0, int((t - radius) * frame_rate))
    hi = min(len(env), int((t + radius) * frame_rate) + 1)
    if hi <= lo:
        return t
    i = lo + int(np.argmax(env[lo:hi]))
    return i / frame_rate + FFT_SIZE / 2 / (frame_rate * HOP) + ONSET_LATENCY


def beat_energy(mono, rate, beats, period):
    power = np.concatenate([[0.0], np.cumsum(mono.astype(np.float64) ** 2)])
    out = np.zeros(len(beats))
    for i, t in enumerate(beats):
        a = int(np.clip(t * rate, 0, len(mono) - 1))
        b = int(np.clip((t + period) * rate, a + 1, len(mono)))
        out[i] = np.sqrt((power[b] - power[a]) / max(b - a, 1))
    ref = np.percentile(out, 95) if len(out) else 1.0
    return np.clip(out / max(ref, 1e-6), 0.0, 1.0)


def find_drop(mono, rate):
    hop = int(rate * 0.25)
    n = len(mono) // hop
    rms = np.sqrt((mono[: n * hop].reshape(n, hop) ** 2).mean(axis=1))
    before, after = 12, 8
    if n <= before + after + 1:
        return 0.0
    cs = np.concatenate([[0.0], np.cumsum(rms)])
    idx = np.arange(before, n - after)
    score = (cs[idx + after] - cs[idx]) / after - (cs[idx] - cs[idx - before]) / before
    limit = max(1, int(len(idx) * 0.85))
    return float(idx[int(np.argmax(score[:limit]))] * 0.25)


class TimeMap:
    def __init__(self, start, end, sr, slow_from=None, slow_to=1.0, ramp=2.0):
        self.start = float(start)
        self.end = float(end)
        self.sr = sr
        slow = slow_from is not None and slow_to < 0.999
        if not slow:
            n = int(round((self.end - self.start) * sr))
            self.src = self.start + np.arange(n) / sr
            self.slow_out_start = None
        else:
            ramp = max(float(ramp), 1e-3)
            t_s = max(0.0, float(slow_from) - self.start)
            limit = t_s + ramp + (self.end - slow_from) / slow_to + 1.0
            t = np.arange(int(limit * sr)) / sr
            u = np.clip((t - t_s) / ramp, 0.0, 1.0)
            speed = np.exp(np.log(slow_to) * (u * u * (3.0 - 2.0 * u)))
            consumed = np.cumsum(speed) / sr
            src = self.start + consumed - speed / sr
            n = int(np.searchsorted(src, self.end))
            self.src = src[:n]
            self.slow_out_start = t_s
        self.duration = len(self.src) / sr

    def render(self, stereo):
        pos = self.src * self.sr
        i0 = np.clip(np.floor(pos).astype(np.int64), 0, len(stereo) - 2)
        frac = (pos - i0).astype(np.float32)[:, None]
        out = stereo[i0] * (1.0 - frac) + stereo[i0 + 1] * frac
        fade_in = min(int(0.004 * self.sr), len(out))
        fade_out = min(int(0.35 * self.sr), len(out))
        if fade_in:
            out[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)[:, None]
        if fade_out:
            out[-fade_out:] *= np.linspace(1.0, 0.0, fade_out, dtype=np.float32)[:, None]
        return out.astype(np.float32)

    def output_time(self, src_times):
        grid = np.arange(len(self.src)) / self.sr
        return np.interp(src_times, self.src, grid)


def write_wav(path, stereo, sr):
    pcm = (np.clip(stereo, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes(pcm.tobytes())


def click_track(bpm, seconds, sr=SAMPLE_RATE, offset=0.0):
    n = int(seconds * sr)
    out = np.zeros((n, 2), dtype=np.float32)
    period = 60.0 / bpm
    t = np.arange(int(0.08 * sr)) / sr
    rng = np.random.default_rng(1)
    burst = (np.cos(2 * np.pi * 55 * t) * np.exp(-t * 35) + 0.3 * rng.standard_normal(len(t)) * np.exp(-t * 200)).astype(np.float32)
    k = 0
    while offset + k * period < seconds - 0.1:
        s = int((offset + k * period) * sr)
        gain = 1.0 if k % 4 == 0 else 0.7
        out[s : s + len(burst)] += burst[:, None] * gain
        k += 1
    return out
