from functools import lru_cache

from PIL import Image, ImageDraw

from . import style

MARGIN = 36
GAP = 14
FOOTER_MAX = 150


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
    for i, mask in enumerate(rows):
        if y >= canvas.height:
            break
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
    for i, mask in enumerate(cols):
        if x >= canvas.width:
            break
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
    faces = ("sans", "serif", "narrow") if mixed else ("sans", "serif")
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
    faces = ("sans", "serif", "slant")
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
    footer = copy.footer()
    footer_mask = None
    if footer:
        footer_mask = word_mask(footer, "narrow", w - 2 * MARGIN)
        if footer_mask.height > FOOTER_MAX:
            scale = FOOTER_MAX / footer_mask.height
            footer_mask = footer_mask.resize((max(1, int(footer_mask.width * scale)), FOOTER_MAX), Image.LANCZOS)
    reserve = (footer_mask.height + GAP * 3) if footer_mask else 0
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
    if footer_mask:
        x = (w - footer_mask.width) // 2
        y = y0 + total + GAP * 2
        canvas.paste(fg, (x, y, x + footer_mask.width, y + footer_mask.height), footer_mask)
    return canvas


def giant(w, h, word, pair):
    bg, fg = pair
    parts = word.split() or [word]
    if len(parts) == 1:
        parts = parts * 3
    height = (h - 2 * MARGIN - GAP * (len(parts) - 1)) // len(parts)
    canvas = Image.new("RGB", (w, h), bg)
    y = MARGIN
    for part in parts:
        mask = word_mask(part, "narrow", w - 2 * MARGIN).resize((w - 2 * MARGIN, height), Image.LANCZOS)
        canvas.paste(fg, (MARGIN, y, w - MARGIN, y + height), mask)
        y += height + GAP
    return canvas


def compose(layout, w, h, words, copy, pair, rng):
    if layout == "card":
        return card(w, h, copy, pair)
    if layout == "giant":
        return giant(w, h, pick(rng, words), pair)
    if layout == "vertical":
        return vertical(w, h, words, pair, rng)
    return stack(w, h, words, pair, rng, mixed=(layout == "mix"))
