import subprocess

import numpy as np
from PIL import Image, ImageOps

from . import effects, media, style, typeset
from .poster import PosterScene
from .ffmpeg import ffmpeg_exe

GRAIN_BANK = 6
GRAIN_SIGMA = 18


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


class Renderer:
    def __init__(self, width, height, fps, photos, copy, seed=7, poster=None, entrance="swing"):
        self.w, self.h, self.fps = width, height, fps
        self.photos = list(photos)
        self.copy = copy
        self.words = copy.words() or ["KONNECT"]
        self.look = style.look_for(seed)
        hook_words = copy.hook_words() or self.words[:1]
        shift = self.look.hook_shift % len(hook_words)
        self.hook_words = hook_words[shift:] + hook_words[:shift]
        self.strips = {}
        self.photo_cuts = {}
        self.hook_images = {}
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
        self.flash_mask = np.clip(1.25 - 0.62 * r ** 1.8, 0.35, 1.25).astype(np.float32)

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
            g = np.clip((g - 0.47) * 1.55 + 0.5, 0.0, 1.0)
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

    def _hook(self, cut):
        key = cut.word % len(self.hook_words)
        if key not in self.hook_images:
            pair = self.look.hook_pairs[key % len(self.look.hook_pairs)]
            self.hook_images[key] = typeset.giant(self.w, self.h, self.hook_words[key], pair)
        return np.asarray(self.hook_images[key])

    def _strip(self, word, face, pair, height):
        key = (word, face, pair, height)
        if key not in self.strips:
            bg, fg = pair
            strip = Image.new("RGB", (self.w, height), bg)
            mask = typeset.word_mask(word, face, int(self.w * 0.92))
            scale = min(1.0, height * 0.76 / mask.height)
            mask = mask.resize((max(1, int(mask.width * scale)), max(1, int(mask.height * scale))), Image.LANCZOS)
            x, y = (self.w - mask.width) // 2, (height - mask.height) // 2
            strip.paste(fg, (x, y, x + mask.width, y + mask.height), mask)
            self.strips[key] = np.asarray(strip)
        return self.strips[key]

    def _frame_photo(self, cut, img, arr):
        ordinal = self.photo_cuts.setdefault(cut.start, len(self.photo_cuts))
        if self.look.frame == "full" or (self.look.frame == "split" and ordinal % 2):
            return arr
        word = self.words[cut.seed % len(self.words)]
        out = np.array(arr)
        if self.look.frame == "bars":
            height, edge = self.h // 9, max(2, self.w // 40)
            out[:, :edge] = style.MAGENTA
            out[:, -edge:] = style.MAGENTA
            out[:height] = self._strip(word, "sans", (style.MAGENTA, style.BLACK), height)
            out[-height:] = self._strip(word, "serif", (style.BLACK, style.WHITE), height)
            return out
        height = self.h // 10
        top = (self.h - height) // 2
        rest = self.h - top - height
        detail = np.asarray(effects.zoom(img, 1.8, 0.0, -self.h * 0.12))
        out[:top] = arr[self.h // 8 : self.h // 8 + top]
        out[top : top + height] = self._strip(word, "serif", (style.RED, style.BLACK), height)
        out[top + height :] = detail[(self.h - rest) // 2 : (self.h - rest) // 2 + rest]
        return out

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
            return self._finish(self._solid(self.look.flash[cut.flash_color % len(self.look.flash)]), rng, 0.3)
        if cut.kind == "hook":
            return self._finish(self._hook(cut), rng, 0.35)
        if cut.kind == "strobe":
            if self.bases_for != cut.start:
                self.bases = {}
                self.bases_for = cut.start
            return self._finish(self._strobe(cut, i), rng, 0.35)

        second_half = n >= 6 and i >= n // 2
        img = self._base(cut, cut.kind == "text" and second_half)
        if cut.kind != "photo":
            return self._finish(np.asarray(img), rng, 0.3)
        img = img.frame(i)
        if n >= 8 and second_half and cut.seed % 3 == 0:
            img = effects.zoom(img, 1.3, 0.0, -self.h * 0.04)
        arr = np.asarray(img)
        since = i - cut.flash
        if cut.invert and 2 <= since < 4:
            arr = tone_table(cut.tint)[255 - arr.max(axis=2)]
        elif since == 0:
            arr = np.minimum(arr.astype(np.uint16) * 3 // 2, 255).astype(np.uint8)
        return self._finish(self._frame_photo(cut, img, arr), rng, 1.0)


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
