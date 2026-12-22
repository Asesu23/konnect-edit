from functools import lru_cache

import numpy as np
from PIL import Image, ImageFilter


def ease_out(value):
    return 1.0 - (1.0 - min(1.0, max(0.0, value))) ** 3


def zoom(img, factor, dx=0.0, dy=0.0):
    w, h = img.size
    cw, ch = w / factor, h / factor
    x = min(max((w - cw) / 2 + dx, 0), w - cw)
    y = min(max((h - ch) / 2 + dy, 0), h - ch)
    return img.resize((w, h), Image.BICUBIC, box=(x, y, x + cw, y + ch))


def zoom_blur(img, strength):
    mid = Image.blend(img, zoom(img, 1.0 + strength), 0.5)
    return Image.blend(mid, zoom(img, 1.0 + strength * 2), 0.34)


def scroll(arr, bands, offset, axis=1):
    out = np.array(arr)
    for k, (a, b) in enumerate(bands):
        if b <= a:
            continue
        shift = offset if k % 2 == 0 else -offset
        if axis == 1:
            out[a:b] = np.roll(out[a:b], shift, axis=1)
        else:
            out[:, a:b] = np.roll(out[:, a:b], shift, axis=0)
    return out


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


def rgb_shift(arr, dx, dy=0):
    if not dx and not dy:
        return arr
    out = np.array(arr)
    out[..., 0] = np.roll(arr[..., 0], (dy, dx), axis=(0, 1))
    out[..., 2] = np.roll(arr[..., 2], (-dy, -dx), axis=(0, 1))
    return out


def wave(arr, amplitude, phase, periods=3.0):
    h, w = arr.shape[:2]
    shift = (amplitude * np.sin(np.linspace(0.0, periods * 2.0 * np.pi, h) + phase)).astype(np.int32)
    columns = (np.arange(w)[None, :] - shift[:, None]) % w
    return arr[np.arange(h)[:, None], columns]


def slices(arr, rng, strength):
    out = np.array(arr)
    h, w = out.shape[:2]
    reach = int(w * 0.35 * strength)
    for _ in range(9):
        band = int(rng.integers(h // 60, h // 9))
        y = int(rng.integers(0, h - band))
        part = np.roll(out[y:y + band], int(rng.integers(-reach, reach + 1)), axis=1)
        out[y:y + band] = part
    return out


def mirror(arr, mode):
    out = np.array(arr)
    h, w = out.shape[:2]
    if mode in (0, 2):
        out[:, w - w // 2:] = out[:, :w // 2][:, ::-1]
    if mode in (1, 2):
        out[h - h // 2:] = out[:h // 2][::-1]
    return out


@lru_cache(maxsize=4)
def _dot_grid(h, w, cell):
    y = np.arange(h) % cell - cell / 2 + 0.5
    x = np.arange(w) % cell - cell / 2 + 0.5
    return (y[:, None] ** 2 + x[None, :] ** 2).astype(np.float32)


def halftone(arr, cell, ink, paper):
    h, w = arr.shape[:2]
    light = arr[cell // 2::cell, cell // 2::cell].max(axis=2).astype(np.float32) / 255.0
    light = np.repeat(np.repeat(light, cell, axis=0), cell, axis=1)
    light = np.pad(light, ((0, max(0, h - light.shape[0])), (0, max(0, w - light.shape[1]))), mode="edge")[:h, :w]
    dots = _dot_grid(h, w, cell) < light * (cell * 0.72) ** 2
    return np.where(dots[..., None], np.array(ink, np.uint8), np.array(paper, np.uint8))


def xerox(arr, ink, paper, level):
    return np.where((arr.max(axis=2) > level)[..., None], np.array(paper, np.uint8), np.array(ink, np.uint8))


def echo(img, spread, copies=3):
    out = np.asarray(img)
    for k in range(1, copies + 1):
        layer = np.asarray(zoom(img, 1.0 + spread * k))
        out = np.maximum(out, (layer * (1.0 - 0.18 * k)).astype(np.uint8))
    return out


def spin(img, degrees):
    if abs(degrees) < 0.2:
        return img
    turned = img.rotate(degrees, Image.BILINEAR)
    return zoom(turned, 1.0 + abs(degrees) * 0.031)


def pixelate(arr, block):
    if block < 2:
        return arr
    h, w = arr.shape[:2]
    small = arr[::block, ::block]
    return np.repeat(np.repeat(small, block, axis=0), block, axis=1)[:h, :w]


def bloom(arr):
    img = Image.fromarray(arr)
    small = img.resize((img.width // 6, img.height // 6), Image.BILINEAR)
    glow = small.point(lambda v: max(0, v - 120) * 2).filter(ImageFilter.GaussianBlur(5))
    glow = np.asarray(glow.resize(img.size, Image.BILINEAR), dtype=np.uint16)
    return (255 - (255 - arr.astype(np.uint16)) * (255 - glow) // 255).astype(np.uint8)


def scanlines(arr, offset):
    out = np.array(arr)
    step = max(4, out.shape[0] // 320)
    for k in range(step // 2):
        rows = out[(offset + k) % step::step]
        rows[...] = (rows.astype(np.uint16) * 3 // 4).astype(np.uint8)
    return out
