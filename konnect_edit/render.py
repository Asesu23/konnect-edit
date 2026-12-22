import math
import subprocess

import numpy as np
from PIL import Image, ImageOps

from . import effects, media, style, typeset
from .poster import PosterScene
from .ffmpeg import ffmpeg_exe

GRAIN_BANK = 6
GRAIN_SIGMA = 14


def cover(img, w, h, rng):
    zoom = rng.uniform(1.0, 1.12)
    iw, ih = img.size
    scale = max(w / iw, h / ih)
    cw = w / (scale * zoom)
    ch = h / (scale * zoom)
    x0 = (iw - cw) * rng.uniform(0.4, 0.6)
    y0 = (ih - ch) * rng.uniform(0.2, 0.45)
    return img.resize((w, h), Image.LANCZOS, box=(x0, y0, x0 + cw, y0 + ch))


def tone_table(tint):
    stops = np.array(style.TINTS[tint], dtype=np.float32)
    x = np.arange(256)
    return np.stack([np.interp(x, (0, 140, 255), stops[:, c]) for c in range(3)], axis=1).astype(np.uint8)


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


def n_half(cut):
    return cut.length // 2 if cut.length >= 10 else cut.length


class Renderer:
    def __init__(self, width, height, fps, photos, copy, seed=7, poster=None, entrance="swing"):
        self.w, self.h, self.fps = width, height, fps
        self.photos = list(photos)
        self.copy = copy
        self.words = copy.words() or ["KONNECT"]
        self.hook_words = copy.hook_words() or self.words[:1]
        self.hook_images = {}
        self.overlays = {}
        self.stamp = None
        self.rng = np.random.default_rng(seed)
        self.deck = []
        self.last_photo = None
        self.bases = {}
        self.bases_for = None
        self.phases = {}
        self.poster = None
        if poster:
            accent = (style.RED, style.MAGENTA)[seed % 2]
            self.poster = PosterScene(poster, width, height, fps, self._backdrop(), accent, entrance)
        half = ((height + 1) // 2, (width + 1) // 2)
        self.grain = [
            np.clip(self.rng.standard_normal(half) * GRAIN_SIGMA, -127, 127).astype(np.int8)
            for _ in range(GRAIN_BANK)
        ]
        yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
        r = np.sqrt(((xx - 0.5 * width) / (0.75 * width)) ** 2 + ((yy - 0.42 * height) / (0.62 * height)) ** 2)
        self.flash_mask = np.clip(1.18 - 0.5 * r ** 1.8, 0.4, 1.18).astype(np.float32)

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
        spare = clip.duration - cut.length / self.fps - 0.1
        phase = self.phases.get(clip.path)
        phase = cut_rng.random() if phase is None else (phase + 0.618034) % 1.0
        self.phases[clip.path] = phase
        start = phase * max(0.0, spare)
        return media.read_frames(clip, start, cut.length, self.w, self.h, self.fps)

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
        lo, hi = np.percentile(np.asarray(frames[len(frames) // 2])[::4, ::4], (1, 99)) / 255.0
        table = tone_table(cut.tint)

        def grade(frame):
            g = np.asarray(frame, dtype=np.float32) / 255.0
            g = np.clip((g - lo) / max(hi - lo, 1e-3), 0.0, 1.0) * self.flash_mask
            g = np.clip((g - 0.46) * 1.35 + 0.5, 0.0, 1.0)
            return Image.fromarray(table[(g * 255).astype(np.uint8)])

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

    def _hook(self, cut, i):
        key = cut.word % len(self.hook_words)
        if key not in self.hook_images:
            pair = style.HOOK_PAIRS[key % len(style.HOOK_PAIRS)]
            self.hook_images[key] = typeset.giant(self.w, self.h, self.hook_words[key], pair)
        punch = math.exp(-i / 1.8)
        img = effects.zoom(self.hook_images[key], 1.0 + 0.22 * punch + 0.006 * i)
        if cut.start > 0:
            img = effects.aberration(img, 0.03 * punch)
        return np.asarray(img)

    def _photo(self, cut, i, img, rng):
        n = cut.length
        punch = math.exp(-i / 1.8)
        drift = i / max(1, n - 1)
        zoom = 1.02 + 0.1 * (drift if cut.seed % 2 else 1.0 - drift) + 0.18 * punch
        if n >= 6 and i >= n // 2:
            zoom += 0.16
        dx = dy = 0.0
        hit = cut.hot or cut.flash > 0
        if hit:
            amp = self.w * 0.045 * math.exp(-i / 3.0)
            dx, dy = rng.uniform(-amp, amp, 2)
            zoom = max(zoom, 1.0 + 2.4 * amp / self.w)
        img = effects.zoom(img, zoom, dx, dy)
        since = i - cut.flash
        if hit and since < 2:
            img = effects.zoom_blur(img, 0.05)
        img = effects.aberration(img, 0.035 * punch)
        arr = self._look(cut, i, img)
        if cut.invert and 2 <= since < 4:
            arr = tone_table(cut.tint)[255 - arr.max(axis=2)]
        variant = cut.seed % 5
        if variant == 1:
            arr = self._triptych(cut, i, arr)
        elif variant == 0:
            arr = self._overlay(cut, i, arr)
        return arr

    def _look(self, cut, i, img):
        look = (cut.seed >> 3) % 7
        if 1 <= look <= 4 and i >= max(3, cut.length // 3):
            return np.asarray(img)
        punch = math.exp(-i / 2.5)
        ink = style.TINTS[cut.tint][1] if cut.tint != "bw" else (style.RED, style.MAGENTA)[cut.seed % 2]
        if look == 0:
            return effects.echo(img, 0.05 + 0.09 * punch + 0.004 * i)
        arr = np.asarray(img)
        if look == 1:
            return effects.halftone(arr, max(5, self.w // 75), ink, style.BLACK)
        if look == 2:
            paper = style.WHITE if (i // 3) % 2 == 0 else ink
            return effects.xerox(arr, style.BLACK, paper, 105)
        if look == 3:
            return effects.mirror(arr, (cut.seed >> 9) % 3)
        if look == 4:
            return effects.wave(arr, self.w * (0.02 + 0.08 * punch), i * 0.9)
        if look == 5:
            return effects.bloom(arr)
        if (i // 3) % 2:
            names = [name for name in ("bw", "red", "magenta") if name != cut.tint]
            return tone_table(names[(i // 6) % 2])[arr.max(axis=2)]
        return arr

    def _hit(self, cut, i, arr, rng):
        since = i - cut.flash if cut.kind != "strobe" else i % 4
        if since < 0:
            return arr
        force = math.exp(-since / 2.0)
        kind = (cut.seed >> 7) % 5
        if since < (3 if cut.kind == "photo" else 5):
            if kind == 0:
                arr = effects.slices(arr, rng, force)
            elif kind == 1:
                arr = effects.wave(arr, self.w * 0.16 * force, since * 2.1, 7.0)
            elif kind == 2:
                turn = (1 if cut.seed % 2 else -1) * 13.0 * force
                arr = np.asarray(effects.spin(Image.fromarray(arr), turn))
            elif kind == 3:
                arr = effects.pixelate(arr, int(self.w / 14 * force))
            else:
                arr = effects.echo(Image.fromarray(arr), 0.14 * force)
        arr = effects.rgb_shift(arr, int(self.w * (0.045 * force + 0.004)), int(self.h * 0.006 * force))
        if i >= n_half(cut) and i < n_half(cut) + 2:
            arr = effects.slices(arr, rng, 0.6)
        return arr

    def _stamp(self, arr):
        if self.stamp is None:
            text = self.copy.date.strip() or self.words[0]
            mask = typeset.word_mask(text, "sans", int(self.w * 0.24))
            ys, xs = np.nonzero(np.asarray(mask) > 127)
            self.stamp = (ys + int(self.h * 0.79), xs + int(self.w * 0.68))
        ys, xs = self.stamp
        out = np.array(arr)
        out[ys, xs] = style.RED
        return out

    def _triptych(self, cut, i, arr):
        third = self.h // 3
        band = arr[self.h // 6 : self.h // 6 + third]
        light = band.max(axis=2)
        others = [name for name in ("bw", "red", "magenta") if name != cut.tint]
        out = np.zeros_like(arr)
        shift = int(self.w * 0.018 * i + self.w * 0.3 * math.exp(-i / 1.8))
        out[:third] = np.roll(tone_table(others[0])[light], shift, axis=1)
        out[third : 2 * third] = band
        out[2 * third : 3 * third] = np.roll(tone_table(others[1])[light], -shift, axis=1)
        return out

    def _overlay(self, cut, i, arr):
        mode = (cut.seed // 5) % 3
        word = self.words[(cut.seed // 15) % len(self.words)]
        if (word, mode) not in self.overlays:
            self.overlays[(word, mode)] = typeset.overlay(self.w, self.h, word, mode)
        layer, bands = self.overlays[(word, mode)]
        shift = int(self.w * 0.02 * i + self.w * 0.3 * math.exp(-i / 1.8))
        alpha = np.asarray(layer)
        alpha = effects.scroll(alpha, bands, shift, axis=0 if mode == 1 else 1)
        if cut.tint == "bw":
            color = style.RED if cut.seed % 2 else style.MAGENTA
        else:
            color = style.WHITE
        out = np.array(arr)
        ys, xs = np.nonzero(alpha)
        weight = alpha[ys, xs].astype(np.float32)[:, None] / 255.0
        out[ys, xs] = (out[ys, xs] * (1.0 - weight) + np.array(color, dtype=np.float32) * weight).astype(np.uint8)
        return out

    def _text(self, cut, i, img):
        punch = math.exp(-i / 1.6)
        shift = int(self.w * 0.022 * i + self.w * 0.28 * punch)
        arr = np.asarray(img)
        if img.info.get("columns"):
            arr = effects.scroll(arr, img.info["columns"], shift, axis=0)
        elif img.info.get("rows"):
            arr = effects.scroll(arr, img.info["rows"], shift, axis=1)
        out = effects.zoom(Image.fromarray(arr), 1.0 + 0.1 * punch + 0.002 * i)
        if cut.hot:
            out = effects.aberration(out, 0.025 * punch)
        return np.asarray(out)

    def _strobe(self, cut, i):
        step = (cut.seed + i // 2) % len(style.STROBE)
        if step not in self.bases:
            word = self.words[cut.seed % len(self.words)]
            self.bases[step] = typeset.giant(self.w, self.h, word, style.STROBE[step])
        return np.asarray(self.bases[step])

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
        if cut.kind == "hook":
            return self._finish(self._hit(cut, i, self._hook(cut, i), rng), rng, 0.35)
        if cut.kind == "strobe":
            if self.bases_for != cut.start:
                self.bases = {}
                self.bases_for = cut.start
            frame = Image.fromarray(self._strobe(cut, i))
            arr = np.asarray(effects.zoom(frame, 1.0 + 0.14 * ((i // 2) % 2)))
            return self._finish(self._hit(cut, i, arr, rng), rng, 0.35)

        second_half = n >= 6 and i >= n // 2
        swap = cut.kind == "text" and second_half and cut.seed % 3 != 0
        img = self._base(cut, swap)
        if cut.kind == "photo":
            arr = self._photo(cut, i, img.frame(i), rng)
        elif cut.kind == "text":
            arr = self._text(cut, i, img)
        else:
            arr = np.asarray(img)
        arr = self._hit(cut, i, arr, rng)
        if cut.kind == "photo":
            arr = effects.scanlines(arr, i)
            if cut.seed % 3 == 1:
                arr = self._stamp(arr)
        if cut.kind == "photo" and i == cut.flash:
            arr = np.minimum(arr.astype(np.uint16) * 3 // 2, 255).astype(np.uint8)
        if cut.hot and i - cut.flash < 3 and cut.seed % 3 == 0:
            arr = effects.glitch(arr, rng)
        return self._finish(arr, rng, 1.0 if cut.kind == "photo" else 0.3)


class Encoder:
    def __init__(self, path, width, height, fps, audio_path, crf=18):
        maxrate = int(width * height * fps * 0.25)
        cmd = [
            ffmpeg_exe(), "-v", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps), "-i", "-",
        ]
        if audio_path:
            cmd += ["-i", str(audio_path), "-map", "0:v", "-map", "1:a"]
        cmd += [
            "-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-profile:v", "high", "-r", str(fps),
            "-maxrate", str(maxrate), "-bufsize", str(maxrate * 2),
            *(["-c:a", "aac", "-b:a", "192k", "-shortest"] if audio_path else ["-an"]),
            "-movflags", "+faststart", str(path),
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
