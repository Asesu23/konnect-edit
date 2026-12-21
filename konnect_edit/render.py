import subprocess

import numpy as np
from PIL import Image, ImageOps

from . import effects, media, style, typeset
from .poster import PosterScene
from .ffmpeg import ffmpeg_exe

GRAIN_BANK = 6
SLOW_CLIP_SPEED = 0.4


def cover(img, w, h, rng):
    zoom = rng.uniform(1.0, 1.7)
    iw, ih = img.size
    scale = max(w / iw, h / ih)
    cw = w / (scale * zoom)
    ch = h / (scale * zoom)
    x0 = (iw - cw) * rng.uniform(0.25, 0.75)
    y0 = (ih - ch) * rng.uniform(0.2, 0.7)
    out = img.resize((w, h), Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))
    if rng.random() < 0.5:
        out = ImageOps.mirror(out)
    return out


def placeholder(seed, w, h):
    rng = np.random.default_rng(seed)
    sw, sh = max(8, w // 6), max(8, h // 6)
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    g = rng.normal(0.12, 0.04, (sh, sw)).astype(np.float32)
    for _ in range(int(rng.integers(3, 8))):
        cx, cy = rng.uniform(0, sw), rng.uniform(0, sh)
        r = rng.uniform(0.05, 0.28) * sw
        g += rng.uniform(0.3, 1.0) * np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r)))
    fx = sw * rng.uniform(0.35, 0.65)
    g += 0.9 * np.exp(-(((xx - fx) / (0.14 * sw)) ** 2 + ((yy - 0.55 * sh) / (0.38 * sh)) ** 2))
    img = Image.fromarray((np.clip(g, 0, 1) * 255).astype(np.uint8))
    return img.resize((w, h), Image.BICUBIC)


class Shot:
    def __init__(self, frames, grade):
        self.frames = frames
        self.grade = grade
        self.index = None
        self.image = None

    def frame(self, i):
        index = min(i, len(self.frames) - 1)
        if index != self.index:
            self.index, self.image = index, self.grade(self.frames[index])
        return self.image


class Renderer:
    def __init__(self, width, height, fps, photos, copy, seed=7, poster=None,
                 motion="shake", entrance="swing",
                 accent=style.RED):
        self.w, self.h, self.fps = width, height, fps
        self.photos = list(photos)
        self.copy = copy
        self.words = copy.words() or ["KONNECT"]
        self.rng = np.random.default_rng(seed)
        self.deck = []
        self.last_photo = None
        self.bases = {}
        self.bases_for = None
        self.phases = {}
        self.motion = motion
        self.poster = None
        if poster:
            self.poster = PosterScene(poster, width, height, fps, self._backdrop(), accent, entrance, seed)
        half = ((height + 1) // 2, (width + 1) // 2)
        self.grain = [
            np.clip(self.rng.standard_normal(half) * 24, -127, 127).astype(np.int8)
            for _ in range(GRAIN_BANK)
        ]
        yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
        r = np.sqrt(((xx - 0.5 * width) / (0.75 * width)) ** 2 + ((yy - 0.42 * height) / (0.62 * height)) ** 2)
        self.flash_mask = np.clip(1.25 - 0.85 * r ** 1.6, 0.15, 1.25).astype(np.float32)

    def _next_photo(self):
        if not self.photos:
            return None
        if not self.deck:
            self.deck = list(range(len(self.photos)))
            self.rng.shuffle(self.deck)
            if len(self.deck) > 1 and self.deck[-1] == self.last_photo:
                self.deck[0], self.deck[-1] = self.deck[-1], self.deck[0]
        self.last_photo = self.deck.pop()
        return self.photos[self.last_photo]

    def _backdrop(self):
        for item in self.photos:
            if isinstance(item, media.Clip):
                frames = media.read_frames(item, item.duration / 2, 1, self.w, self.h, self.fps)
                if frames:
                    return frames[0]
                continue
            try:
                with Image.open(item) as source:
                    return ImageOps.exif_transpose(source).convert("L")
            except OSError:
                continue
        return None

    def _clip_frames(self, clip, cut, cut_rng):
        speed = SLOW_CLIP_SPEED if cut.slow else 1.0
        spare = clip.duration - cut.length / self.fps * speed - 0.1
        phase = self.phases.get(clip.path)
        phase = cut_rng.random() if phase is None else (phase + 0.618034) % 1.0
        self.phases[clip.path] = phase
        start = phase * max(0.0, spare)
        frames = media.read_frames(clip, start, cut.length, self.w, self.h, self.fps, speed)
        return [cover(f, self.w, self.h, np.random.default_rng(cut.seed)) for f in frames]

    def _sources(self, cut):
        cut_rng = np.random.default_rng(cut.seed)
        item = self._next_photo()
        if isinstance(item, media.Clip):
            frames = self._clip_frames(item, cut, cut_rng)
            if frames:
                return frames
        elif item is not None:
            try:
                img = Image.open(item)
                img.draft("RGB", (self.w * 2, self.h * 2))
                img = ImageOps.exif_transpose(img).convert("L")
                return [cover(img, self.w, self.h, cut_rng)]
            except OSError:
                pass
        return [placeholder(cut.seed, self.w, self.h)]

    def _photo_base(self, cut):
        frames = self._sources(cut)
        lo, hi = np.percentile(np.asarray(frames[0])[::4, ::4], (3, 97)) / 255.0
        tint = np.array(style.TINTS[cut.tint], dtype=np.float32)

        def grade(frame):
            g = np.asarray(frame, dtype=np.float32) / 255.0
            g = np.clip((g - lo) / max(hi - lo, 1e-3), 0.0, 1.0) * self.flash_mask
            g = np.clip((g - 0.45) * 1.9 + 0.5, 0.0, 1.0)
            if cut.invert:
                g = 1.0 - g
            return Image.fromarray((g[..., None] * tint).astype(np.uint8))

        return Shot(frames, grade)

    def _text_base(self, cut, swap):
        bg, fg = style.PAIRS[cut.pair]
        if cut.invert != swap and cut.kind == "text":
            bg, fg = fg, bg
        rng = np.random.default_rng(cut.seed)
        return typeset.compose(cut.layout, self.w, self.h, self.words, self.copy, (bg, fg), rng)

    def _base(self, cut, swap=False):
        if self.bases_for != cut.start:
            self.bases = {}
            self.bases_for = cut.start
        key = (cut.kind, swap)
        if key not in self.bases:
            if cut.kind == "photo":
                self.bases[key] = self._photo_base(cut)
            else:
                self.bases[key] = self._text_base(cut, swap)
        return self.bases[key]

    def _solid(self, color):
        return np.full((self.h, self.w, 3), color, dtype=np.uint8)

    def _finish(self, arr, rng, amount):
        g = self.grain[int(rng.integers(len(self.grain)))]
        g = np.roll(g, (int(rng.integers(g.shape[0])), int(rng.integers(g.shape[1]))), axis=(0, 1))
        g = np.repeat(np.repeat(g, 2, axis=0), 2, axis=1)[: self.h, : self.w]
        noise = (g.astype(np.int16) * int(amount * 16)) >> 4
        out = arr.astype(np.int16) + noise[:, :, None]
        np.clip(out, 0, 255, out=out)
        return out.astype(np.uint8)

    def frame(self, cut, i):
        n = cut.length
        rng = np.random.default_rng((cut.seed, i))
        if cut.kind == "card" and self.poster:
            return self._finish(self.poster.frame(cut, i), rng, 0.25)
        if cut.kind == "blank":
            return self._finish(self._solid(style.BLACK), rng, 0.3)
        if i < cut.flash:
            return self._finish(self._solid(style.FLASH[cut.flash_color % len(style.FLASH)]), rng, 0.3)
        if cut.kind == "strobe":
            color = style.STROBE[(cut.seed + i) % len(style.STROBE)]
            return self._finish(self._solid(color), rng, 0.3)

        swap = cut.kind == "text" and not cut.slow and n >= 4 and i >= n // 2 and cut.seed % 3 != 0
        img = self._base(cut, swap)
        if cut.kind == "photo":
            img = img.frame(i)
        p = (i + 1) / n
        since = i - cut.flash
        punch = 1.0 - effects.ease_out(since / (self.fps * 0.2))
        if cut.slow:
            img = effects.zoom(img, 1.0 + 0.24 * p ** 1.3)
            img = effects.split(img, max(1, round((2 + 26 * p) * self.w / 1080)))
        elif cut.kind == "text":
            img = effects.zoom(img, 1.0 + 0.1 * punch + 0.03 * p)
        elif self.motion == "punch":
            img = effects.zoom(img, 1.02 + 0.18 * (1 - p) ** 2)
        elif self.motion == "push":
            img = effects.zoom(img, 1.02 + 0.14 * p)
        else:
            power = self.w * 0.012 * (1 - p)
            dx, dy = (float(v) for v in rng.uniform(-power, power, 2))
            img = effects.zoom(img, 1.05, dx, dy)
        if cut.kind == "photo":
            img = effects.bloom(img, 0.55)
        if cut.hot and not cut.slow:
            img = effects.zoom_blur(img, 0.13 * punch)
            img = effects.aberration(img, 0.018 * punch)
        arr = np.asarray(img)
        if cut.kind == "photo" and not cut.slow:
            if since == 0:
                arr = np.minimum(arr.astype(np.uint16) * 7 // 4, 255).astype(np.uint8)
            else:
                jitter = max(1, round(self.w * 10 / 1080))
                dx, dy = (int(v) for v in rng.integers(-jitter, jitter + 1, 2))
                arr = np.roll(arr, (dy, dx), axis=(0, 1))
        if cut.hot and i > 0 and cut.kind in ("photo", "text"):
            arr = effects.glitch(arr, rng)
        return self._finish(arr, rng, 1.0 if cut.kind == "photo" else 0.4)


class Encoder:
    def __init__(self, path, width, height, fps, audio_path, crf=21):
        maxrate = int(width * height * fps * 0.18)
        cmd = [
            ffmpeg_exe(), "-v", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps), "-i", "-",
            "-i", str(audio_path),
            "-map", "0:v", "-map", "1:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-profile:v", "high", "-r", str(fps),
            "-maxrate", str(maxrate), "-bufsize", str(maxrate * 2),
            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
            str(path),
        ]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    def write(self, frame):
        self.proc.stdin.write(frame.tobytes())

    def close(self):
        self.proc.stdin.close()
        err = self.proc.stderr.read().decode(errors="replace").strip()
        code = self.proc.wait()
        if code != 0:
            raise RuntimeError(err or "ffmpeg failed to encode the video")
