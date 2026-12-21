import numpy as np
from PIL import Image, ImageFilter, ImageOps

from . import effects, style, typeset

TEASE_SECONDS = 0.8
TEASE_LIMIT = 1.4
BACKDROPS = ((style.BLACK, style.RED), (style.BLACK, style.MAGENTA), (style.RED, style.BLACK))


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
    def __init__(self, path, width, height, fps, words, seed):
        self.w, self.h, self.fps = width, height, fps
        with Image.open(path) as source:
            self.image = ImageOps.exif_transpose(source).convert("RGB")
        self.card = ImageOps.contain(self.image, (int(width * 0.88), int(height * 0.8)), Image.LANCZOS)
        rng = np.random.default_rng(seed)
        self.backdrops = [typeset.compose("stack", width, height, words[:1], None, pair, rng) for pair in BACKDROPS]
        spots = detail_spots(self.image)
        self.spots = [spots[k] for k in rng.permutation(len(spots))]
        self.start = None
        self.cut_start = None
        self.shot = -1
        self.hit = 0
        self.reveal = None

    def frame(self, cut, i):
        now = cut.start + i
        if self.start is None:
            self.start = now
        if cut.start != self.cut_start:
            self.cut_start = cut.start
            self.shot += 1
            self.hit = now
            if self.reveal is None and now - self.start >= TEASE_SECONDS * self.fps:
                self.reveal = self.shot
        if self.reveal is None and now - self.start >= TEASE_LIMIT * self.fps:
            self.reveal = self.shot
            self.hit = now
        since = now - self.hit
        if self.reveal is None:
            return self._close_up(since)
        return self._full(since)

    def _close_up(self, since):
        cx, cy = self.spots[self.shot % len(self.spots)]
        iw, ih = self.image.size
        ch = min(ih * 0.36, iw * 0.8 * self.h / self.w)
        cw = ch * self.w / self.h
        x = min(max(cx * iw - cw / 2, 0), iw - cw)
        y = min(max(cy * ih - ch / 2, 0), ih - ch)
        img = self.image.resize((self.w, self.h), Image.BICUBIC, box=(x, y, x + cw, y + ch))
        return np.asarray(effects.aberration(img, 0.02 if since < 2 else 0.0))

    def _full(self, since):
        canvas = self.backdrops[(self.shot - self.reveal) % len(self.backdrops)].copy()
        card = self.card
        if since < 3:
            card = card.resize((int(card.width * 1.06), int(card.height * 1.06)), Image.BICUBIC)
        x, y = (self.w - card.width) // 2, (self.h - card.height) // 2
        edge = max(2, self.w // 90)
        canvas.paste(style.BLACK, (x - edge, y - edge, x + card.width + edge, y + card.height + edge))
        canvas.paste(card, (x, y))
        return np.asarray(effects.aberration(canvas, 0.012 if since < 2 else 0.0))
