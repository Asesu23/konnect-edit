import math

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from . import effects

TEASE_SECONDS = 0.8
TEASE_LIMIT = 1.4
POSES = {
    "swing": (68.0, 8.0, -7.0),
    "rise": (-10.0, 62.0, 5.0),
    "spin": (34.0, -18.0, 32.0),
}


def coefficients(target, source):
    rows, values = [], []
    for (x, y), (u, v) in zip(target, source):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        values += [u, v]
    return np.linalg.solve(np.array(rows, dtype=float), np.array(values, dtype=float))


def detail_spots(image, count=4):
    small = image.convert("L")
    small.thumbnail((160, 160))
    edges = np.asarray(small.filter(ImageFilter.FIND_EDGES), dtype=np.float32)[2:-2, 2:-2]
    h, w = edges.shape
    rx, ry = max(1, w // 8), max(1, h // 8)
    scored = []
    for y in np.linspace(0.12, 0.88, 9):
        for x in np.linspace(0.2, 0.8, 7):
            cx, cy = int(x * w), int(y * h)
            area = edges[max(0, cy - ry):cy + ry, max(0, cx - rx):cx + rx]
            scored.append((float(area.mean()), float(x), float(y)))
    spots = []
    for _, x, y in sorted(scored, reverse=True):
        if all(abs(x - a) + abs(y - b) > 0.3 for a, b in spots):
            spots.append((x, y))
        if len(spots) == count:
            break
    return spots


class PosterScene:
    def __init__(self, path, width, height, fps, backdrop, accent, entrance, seed):
        self.w, self.h, self.fps = width, height, fps
        self.entrance = entrance
        with Image.open(path) as source:
            self.image = ImageOps.exif_transpose(source).convert("RGB")
        self.card = ImageOps.contain(self.image, (int(width * 0.9), int(height * 0.8)), Image.LANCZOS)
        self.backdrop = self._backdrop(backdrop)
        yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
        r = np.sqrt(((xx - width / 2) / (0.8 * width)) ** 2 + ((yy - height / 2) / (0.5 * height)) ** 2)
        self.glow = (np.clip(1 - r, 0, 1) ** 2)[..., None] * np.array(accent, dtype=np.float32)
        spots = detail_spots(self.image)
        self.spots = [spots[k] for k in np.random.default_rng(seed).permutation(len(spots))]
        self.start = None
        self.reveal = None
        self.hit = 0
        self.cut_start = None
        self.shot = -1

    def _backdrop(self, photo):
        if photo is None:
            return Image.new("RGB", (self.w, self.h), (10, 10, 12))
        img = ImageOps.fit(photo.convert("L"), (self.w, self.h))
        img = img.filter(ImageFilter.GaussianBlur(self.w / 220))
        return img.point(lambda v: v // 5).convert("RGB")

    def frame(self, cut, i):
        now = cut.start + i
        if self.start is None:
            self.start = now
        if cut.start != self.cut_start:
            self.cut_start = cut.start
            self.shot += 1
            self.hit = now
            if self.reveal is None and now - self.start >= TEASE_SECONDS * self.fps:
                self.reveal = now
        if self.reveal is None and now - self.start >= TEASE_LIMIT * self.fps:
            self.reveal = self.hit = self.start + round(TEASE_LIMIT * self.fps)
        if self.reveal is None:
            return self._close_up((now - self.hit) / self.fps)
        return self._hero((now - self.reveal) / self.fps, (now - self.hit) / self.fps)

    def _close_up(self, t):
        cx, cy = self.spots[self.shot % len(self.spots)]
        iw, ih = self.image.size
        ch = min(ih * 0.36, iw * 0.8 * self.h / self.w) / (1.0 + 0.35 * t)
        cw = ch * self.w / self.h
        x = min(max(cx * iw - cw / 2, 0), iw - cw)
        y = min(max(cy * ih - ch / 2, 0), ih - ch)
        img = self.image.resize((self.w, self.h), Image.BICUBIC, box=(x, y, x + cw, y + ch))
        punch = 1 - effects.ease_out(t / 0.22)
        img = effects.zoom_blur(img, 0.22 * punch)
        return np.asarray(effects.aberration(img, 0.004 + 0.03 * punch))

    def _corners(self, t, pulse):
        away = 1 - effects.ease_out(t / 0.75)
        yaw, pitch, roll = (math.radians(a * away) for a in POSES[self.entrance])
        yaw += math.radians(3.5) * math.sin(t * 1.5)
        pitch += math.radians(2.0) * math.sin(t * 1.1 + 1.0)
        scale = 0.95 + 0.04 * effects.ease_out(t / 3.0) + 1.5 * away ** 2 + 0.035 * pulse
        focal = self.w * 2.4
        points = []
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            x, y, z = sx * self.card.width / 2, sy * self.card.height / 2, 0.0
            x, y = x * math.cos(roll) - y * math.sin(roll), x * math.sin(roll) + y * math.cos(roll)
            x, z = x * math.cos(yaw), x * math.sin(yaw)
            y, z = y * math.cos(pitch) - z * math.sin(pitch), y * math.sin(pitch) + z * math.cos(pitch)
            k = focal / (focal + z) * scale
            points.append((self.w / 2 + x * k, self.h / 2 + y * k))
        return points

    def _surface(self, t):
        sweep = (t - 0.35) / 0.7
        if not 0 < sweep < 1:
            return self.card.convert("RGBA")
        w, h = self.card.size
        yy, xx = np.ogrid[0:h, 0:w]
        centre = sweep * (w + h * 0.5 + w * 0.6) - w * 0.3
        light = np.clip(1 - np.abs(xx + yy * 0.5 - centre) / (w * 0.28), 0, 1).astype(np.float32) ** 2
        base = np.asarray(self.card, dtype=np.float32)
        out = base + (255 - base) * light[..., None] * 0.6
        return Image.fromarray(out.astype(np.uint8)).convert("RGBA")

    def _warp(self, surface, corners):
        source = ((0, 0), (surface.width, 0), (surface.width, surface.height), (0, surface.height))
        return surface.transform((self.w, self.h), Image.PERSPECTIVE,
                                 tuple(coefficients(corners, source)), Image.BICUBIC)

    def _hero(self, t, since_hit):
        pulse = math.exp(-since_hit * 11) if t > 0.6 else 0.0
        back = effects.zoom(self.backdrop, 1.05 + 0.05 * effects.ease_out(t / 3.0) + 0.04 * pulse)
        light = effects.ease_out(t / 0.5) * (0.8 + 0.4 * pulse)
        base = np.asarray(back, dtype=np.float32)
        canvas = Image.fromarray(np.minimum(base + self.glow * light, 255).astype(np.uint8))
        surface = self._surface(t)
        card = self._warp(surface, self._corners(t, pulse))
        small = card.getchannel("A").resize((self.w // 8, self.h // 8), Image.BILINEAR)
        shade = small.filter(ImageFilter.GaussianBlur(self.w / 260)).resize((self.w, self.h), Image.BILINEAR)
        canvas.paste((0, 0, 0), (0, self.h // 60), shade.point(lambda v: v * 3 // 4))
        if t < 0.45:
            total = np.zeros((self.h, self.w, 3), dtype=np.uint16)
            for k in range(5):
                past = max(0.0, t - k * 0.012)
                layer = self._warp(surface, self._corners(past, pulse)) if k else card
                sample = canvas.copy()
                sample.paste(layer, (0, 0), layer)
                total += np.asarray(sample, dtype=np.uint16)
            canvas = Image.fromarray((total // 5).astype(np.uint8))
        else:
            canvas.paste(card, (0, 0), card)
        canvas = effects.aberration(canvas, 0.02 * (1 - effects.ease_out(t / 0.5)) + 0.004 * pulse)
        arr = np.asarray(canvas)
        flash = max(0.0, 1 - t / 0.2)
        if flash:
            arr = (arr + (255 - arr.astype(np.float32)) * flash).astype(np.uint8)
        return arr
