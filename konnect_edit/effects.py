import numpy as np
from PIL import Image, ImageFilter


def ease_out(value):
    return 1.0 - (1.0 - min(1.0, max(0.0, value))) ** 3


def zoom(img, factor, dx=0.0, dy=0.0):
    w, h = img.size
    cw, ch = w / factor, h / factor
    x = min(max((w - cw) / 2 + dx, 0), w - cw)
    y = min(max((h - ch) / 2 + dy, 0), h - ch)
    return img.resize((w, h), Image.BILINEAR, box=(x, y, x + cw, y + ch))


def zoom_blur(img, strength):
    if strength < 0.004:
        return img
    for part in (2, 4, 8, 16):
        img = Image.blend(img, zoom(img, 1.0 + strength / part), 0.5)
    return img


def aberration(img, amount):
    if amount < 0.001:
        return img
    r, g, b = img.split()
    return Image.merge("RGB", (zoom(r, 1.0 + amount), zoom(g, 1.0 + amount / 2), b))


def bloom(img, strength):
    small = img.resize((max(1, img.width // 8), max(1, img.height // 8)), Image.BILINEAR)
    glow = small.point(lambda v: max(0, v - 150) * 2).filter(ImageFilter.GaussianBlur(small.width / 30))
    glow = np.asarray(glow.resize(img.size, Image.BILINEAR), dtype=np.float32)
    base = np.asarray(img, dtype=np.float32)
    tone = np.array((1.0, 0.72, 0.8), dtype=np.float32)
    out = 255.0 - (255.0 - base) * (1.0 - glow * tone * strength / 255.0)
    return Image.fromarray(out.astype(np.uint8))
