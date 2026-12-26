import math
import random
from dataclasses import dataclass

from . import style


@dataclass(frozen=True)
class Cut:
    start: int
    end: int
    kind: str
    pair: int
    tint: str
    layout: str
    invert: bool
    seed: int
    hot: bool
    flash: int
    flash_color: int
    word: int = -1

    @property
    def length(self):
        return self.end - self.start


@dataclass
class _Slot:
    frame: int
    beat: int
    sub: int
    div: int
    energy: float
    card: bool = False


POSITIONS = {1: (0.0,), 2: (0.0, 0.75), 4: (0.0, 0.25, 0.5, 0.75)}


TEXT_FIRST_POSITIONS = {**POSITIONS, 2: (0.0, 0.25)}


def divisions(energy, bar_pos, max_div):
    div = 4 if energy >= 0.62 and bar_pos == 3 else 2
    limit = max(1, min(div, max_div))
    return max(d for d in POSITIONS if d <= limit)


def build(beats, energies, duration, fps, card_seconds=2.5, seed=7, max_div=4, strobe=True, hook=3):
    rng = random.Random(seed)
    look = style.look_for(seed)
    lead = int(look.text_first)
    positions = TEXT_FIRST_POSITIONS if look.text_first else POSITIONS
    total = int(math.ceil(duration * fps))
    card_start = total - int(round(card_seconds * fps)) if card_seconds > 0 else total
    card_start = max(card_start, 0)
    pairs = look.pairs

    slots = []
    for i, t0 in enumerate(beats):
        if t0 >= duration:
            break
        t1 = beats[i + 1] if i + 1 < len(beats) else duration
        div = divisions(float(energies[i]), i % 4, max_div)
        while div > 1 and (t1 - t0) * fps / 4 < 2.0:
            div //= 2
        for s, position in enumerate(positions[div]):
            frame = int(round((t0 + (t1 - t0) * position) * fps))
            slots.append(_Slot(frame, i, s, div, float(energies[i])))

    if slots and hook:
        slots[0].frame = 0
    elif not slots or slots[0].frame > 0:
        slots.insert(0, _Slot(0, -1, 0, 1, 0.0))

    cleaned = []
    for slot in slots:
        if slot.frame >= total:
            break
        if cleaned and slot.frame - cleaned[-1].frame < 2:
            continue
        cleaned.append(slot)

    if card_seconds > 0 and card_start < total and not any(s.frame == card_start for s in cleaned):
        prev = max((s for s in cleaned if s.frame < card_start), key=lambda s: s.frame, default=None)
        if prev is not None:
            cleaned = [s for s in cleaned if s.frame < card_start] + [
                _Slot(card_start, prev.beat, 0, 1, prev.energy)
            ] + [s for s in cleaned if s.frame > card_start]
    if card_seconds > 0:
        cleaned = [s for s in cleaned if s.frame <= card_start or s.sub == 0]
    for slot in cleaned:
        if card_seconds > 0 and slot.frame >= card_start:
            slot.card = True
    hook_end = next((s.frame for s in cleaned if s.beat >= 2), None)
    hook = hook if hook_end is not None and hook_end < card_start - fps else 0
    if hook:
        cleaned = [cleaned[0]] + [s for s in cleaned[1:] if s.frame >= hook_end]

    cuts = []
    photo_index = rng.randrange(len(look.tints))
    last_pair = -1
    card_index = 0
    flash_len = max(1, fps // 30)
    for n, slot in enumerate(cleaned):
        end = cleaned[n + 1].frame if n + 1 < len(cleaned) else total
        bar_pos = slot.beat % 4 if slot.beat >= 0 else 0
        hot = slot.energy >= 0.62 and slot.div > 1
        downbeat = slot.beat >= 0 and bar_pos == 0 and slot.sub == 0
        flash = 0
        flash_color = rng.randrange(3)
        if downbeat and strobe and slot.energy >= 0.3:
            flash = flash_len
        seed_value = rng.randrange(1 << 30)

        if n == 0 and hook and (end - slot.frame) // 5 >= 1:
            parts = min(hook, (end - slot.frame) // 5)
            edges = [slot.frame + round((end - slot.frame) * k / parts) for k in range(parts + 1)]
            for k in range(parts):
                cuts.append(Cut(edges[k], edges[k + 1], "hook", k, "bw", "giant", False, seed_value, False, 0, 0, k))
            continue
        if slot.beat < 0:
            kind, pair, tint, layout, invert = "blank", 0, "bw", "stack", False
        elif slot.card:
            kind, layout, invert, tint = "card", "card", False, "bw"
            pair = style.CARD_PAIRS[card_index % len(style.CARD_PAIRS)]
            card_index += 1
            flash = flash_len * 2 if card_index == 1 else 0
        elif strobe and bar_pos == 3 and hot and slot.sub == max(0, slot.div - 1 - lead):
            kind, pair, tint, layout, invert = "strobe", 0, "bw", "stack", False
        else:
            kind = "photo" if slot.sub % 2 == lead else "text"
            pair = rng.choice(pairs)
            if pair == last_pair:
                pair = next((p for p in pairs if p != last_pair), pair)
            last_pair = pair
            tint = look.tints[photo_index % len(look.tints)]
            photo_index += kind == "photo"
            layout = rng.choice(look.layouts)
            invert = (n % 2 == 1) if hot else (rng.random() < 0.35)
        cuts.append(Cut(slot.frame, end, kind, pair, tint, layout, invert, seed_value,
                        hot, min(flash, max(0, end - slot.frame - 1)), flash_color))
    return cuts
