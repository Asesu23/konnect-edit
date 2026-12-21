import numpy as np
from PIL import Image


def ease_out(value):
    return 1.0 - (1.0 - min(1.0, max(0.0, value))) ** 3


def zoom(img, factor, dx=0.0, dy=0.0):
    w, h = img.size
    cw, ch = w / factor, h / factor
    x = min(max((w - cw) / 2 + dx, 0), w - cw)
    y = min(max((h - ch) / 2 + dy, 0), h - ch)
    return img.resize((w, h), Image.BICUBIC, box=(x, y, x + cw, y + ch))


def aberration(img, amount):
    if amount < 0.001:
        return img
    r, g, b = img.split()
    return Image.merge("RGB", (zoom(r, 1.0 + amount), zoom(g, 1.0 + amount / 2), b))


def glitch(arr, rng):
    out = np.array(arr)
    h, w = out.shape[:2]
    for _ in range(int(rng.integers(2, 4))):
        band = int(rng.integers(h // 40, h // 12))
        y = int(rng.integers(0, h - band))
        out[y:y + band] = np.roll(out[y:y + band], int(rng.integers(-w // 10, w // 10 + 1)), axis=1)
    return out
