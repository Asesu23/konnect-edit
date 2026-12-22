from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import style

MARGIN = 36
GAP = 14
FOOTER_MAX = 120


@lru_cache(maxsize=256)
def word_mask(word, face, width):
    probe = style.font(face, 100)
    measured = max(probe.getlength(word), 1.0)
    size = max(8, int(100 * width / measured))
    f = style.font(face, size)
    left, top, right, bottom = f.getbbox(word)
    mask = Image.new("L", (max(1, right - left), max(1, bottom - top)), 0)
    ImageDraw.Draw(mask).text((-left, -top), word, font=f, fill=255)
    if mask.width != width:
        height = max(1, round(mask.height * width / mask.width))
        mask = mask.resize((width, height), Image.LANCZOS)
    return mask


def accent_for(bg, fg):
    if bg in (style.RED, style.MAGENTA):
        return style.WHITE if fg == style.BLACK else style.BLACK
    return style.RED if fg == style.MAGENTA else style.MAGENTA


def pick(rng, items):
    return items[int(rng.integers(len(items)))]


def draw_rows(canvas, rows, y, bg, fg, accent):
    draw = ImageDraw.Draw(canvas)
    bands = canvas.info.setdefault("rows", [])
    for i, mask in enumerate(rows):
        if y >= canvas.height:
            break
        bands.append((max(0, y - GAP // 2), min(canvas.height, max(0, y + mask.height + GAP // 2))))
        slot = i % 6
        color = fg
        if slot in (1, 4):
            draw.rectangle((0, y - GAP // 2, canvas.width, y + mask.height + GAP // 2), fill=fg)
            color = bg
        elif slot == 3:
            color = accent
        x = (canvas.width - mask.width) // 2
        canvas.paste(color, (x, y, x + mask.width, y + mask.height), mask)
        y += mask.height + GAP


def draw_columns(canvas, cols, x, bg, fg, accent):
    draw = ImageDraw.Draw(canvas)
    bands = canvas.info.setdefault("columns", [])
    for i, mask in enumerate(cols):
        if x >= canvas.width:
            break
        bands.append((max(0, x - GAP // 2), min(canvas.width, max(0, x + mask.width + GAP // 2))))
        slot = i % 6
        color = fg
        if slot in (1, 4):
            draw.rectangle((x - GAP // 2, 0, x + mask.width + GAP // 2, canvas.height), fill=fg)
            color = bg
        elif slot == 3:
            color = accent
        y = (canvas.height - mask.height) // 2
        canvas.paste(color, (x, y, x + mask.width, y + mask.height), mask)
        x += mask.width + GAP


def stack(w, h, words, pair, rng, mixed):
    bg, fg = pair
    faces = ("sans", "serif")
    start = int(rng.integers(0, 2))
    word = pick(rng, words)
    rows, total, i = [], 0, 0
    while total < h + 400:
        if mixed:
            word = pick(rng, words)
        mask = word_mask(word, faces[(start + i) % len(faces)], w - 2 * MARGIN)
        rows.append(mask)
        total += mask.height + GAP
        i += 1
    canvas = Image.new("RGB", (w, h), bg)
    y = -int(rng.integers(0, max(1, rows[0].height)))
    draw_rows(canvas, rows, y, bg, fg, accent_for(bg, fg))
    return canvas


def vertical(w, h, words, pair, rng):
    bg, fg = pair
    faces = ("sans", "serif")
    start = int(rng.integers(0, 2))
    word = pick(rng, words)
    cols, total, i = [], 0, 0
    while total < w + 400:
        mask = word_mask(word, faces[(start + i) % len(faces)], h - 2 * MARGIN).rotate(90, expand=True)
        cols.append(mask)
        total += mask.width + GAP
        i += 1
    canvas = Image.new("RGB", (w, h), bg)
    x = -int(rng.integers(0, max(1, cols[0].width)))
    draw_columns(canvas, cols, x, bg, fg, accent_for(bg, fg))
    return canvas


def card(w, h, copy, pair):
    bg, fg = pair
    lines = [(copy.headline.upper(), "sans"), *((a.upper(), "serif") for a in copy.artists()), (copy.city.upper(), "sans")]
    lines = [(t, f) for t, f in lines if t.strip()] or [("KONNECT", "sans")]
    footer = []
    for text in copy.footer():
        mask = word_mask(text, "sans", w - 2 * MARGIN)
        if mask.height > FOOTER_MAX:
            scale = FOOTER_MAX / mask.height
            mask = mask.resize((max(1, int(mask.width * scale)), FOOTER_MAX), Image.LANCZOS)
        footer.append(mask)
    reserve = sum(mask.height + GAP for mask in footer) + GAP * 2 if footer else 0
    available = h - 2 * MARGIN - reserve
    rows, total, i = [], 0, 0
    while i < 60:
        text, face = lines[i % len(lines)]
        mask = word_mask(text, face, w - 2 * MARGIN)
        if rows and total + mask.height > available:
            break
        rows.append(mask)
        total += mask.height + GAP
        i += 1
    block = total + reserve
    y0 = max(MARGIN, (h - block) // 2)
    canvas = Image.new("RGB", (w, h), bg)
    draw_rows(canvas, rows, y0, bg, fg, accent_for(bg, fg))
    y = y0 + total + GAP * 2
    for mask in footer:
        x = (w - mask.width) // 2
        canvas.paste(fg, (x, y, x + mask.width, y + mask.height), mask)
        y += mask.height + GAP
    return canvas


def giant(w, h, word, pair):
    bg, fg = pair
    mask = word_mask(word, "sans", h - 2 * MARGIN).rotate(90, expand=True)
    limit = w - 2 * MARGIN
    if mask.width > limit:
        mask = mask.resize((limit, max(1, round(mask.height * limit / mask.width))), Image.LANCZOS)
    count = max(1, (limit + GAP) // (mask.width + GAP))
    x = (w - count * mask.width - (count - 1) * GAP) // 2
    y = (h - mask.height) // 2
    canvas = Image.new("RGB", (w, h), bg)
    for _ in range(count):
        canvas.info.setdefault("columns", []).append((max(0, x - GAP // 2), min(w, x + mask.width + GAP // 2)))
        canvas.paste(fg, (x, y, x + mask.width, y + mask.height), mask)
        x += mask.width + GAP
    return canvas


def overlay(w, h, word, mode):
    layer = Image.new("L", (w, h), 0)
    bands = []
    if mode == 1:
        mask = word_mask(word, "sans", h - 2 * MARGIN).rotate(90, expand=True)
        limit = int(w * 0.38)
        if mask.width > limit:
            mask = mask.resize((limit, mask.height), Image.LANCZOS)
        layer.paste(mask, (MARGIN, (h - mask.height) // 2))
        return layer, [(0, MARGIN + mask.width + GAP)]
    mask = word_mask(word, "sans" if mode == 0 else "serif", w - 2 * MARGIN)
    if mode == 0:
        padded = Image.new("L", (mask.width + 16, mask.height + 16), 0)
        padded.paste(mask, (8, 8))
        size = max(3, w // 180 * 2 + 1)
        mask = ImageChops.subtract(padded.filter(ImageFilter.MaxFilter(size)), padded)
        y = MARGIN
        while y + mask.height < h:
            layer.paste(mask, ((w - mask.width) // 2, y))
            bands.append((y, y + mask.height))
            y += mask.height + GAP
    else:
        y = int(h * 0.64)
        for _ in range(2):
            if y + mask.height > h:
                break
            layer.paste(mask, ((w - mask.width) // 2, y))
            bands.append((y, y + mask.height))
            y += mask.height + GAP
    return layer, bands


def compose(layout, w, h, words, copy, pair, rng):
    if layout == "card":
        return card(w, h, copy, pair)
    if layout == "giant":
        return giant(w, h, pick(rng, words), pair)
    if layout == "vertical":
        return vertical(w, h, words, pair, rng)
    return stack(w, h, words, pair, rng, mixed=(layout == "mix"))
