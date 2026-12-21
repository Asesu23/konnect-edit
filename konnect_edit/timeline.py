import math
import random
from dataclasses import dataclass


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
    slow: bool
    hot: bool
    flash: int
    flash_color: int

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
    slow: bool
    card: bool = False


def divisions(energy, bar_pos, max_div):
    if energy < 0.3:
        div = 1
    elif energy < 0.62:
        div = 2 if bar_pos == 3 else 1
    else:
        div = max_div if bar_pos == 3 else 2
    return max(1, min(div, max_div))


def build(beats, energies, duration, fps, slow_start=None, card_seconds=2.5, seed=7,
          max_div=4, strobe=True, text_layouts=("stack", "mix", "stack", "mix", "vertical"),
          tints=("bw", "bw", "red", "magenta", "red"), pairs=tuple(range(8)), card_pairs=(0, 2, 1, 3)):
    rng = random.Random(seed)
    total = int(math.ceil(duration * fps))
    card_start = total - int(round(card_seconds * fps)) if card_seconds > 0 else total
    card_start = max(card_start, 0)

    slots = []
    for i, t0 in enumerate(beats):
        if t0 >= duration:
            break
        t1 = beats[i + 1] if i + 1 < len(beats) else duration
        slow = bool(slow_start is not None and t0 >= slow_start - 1e-6)
        div = 1 if slow else divisions(float(energies[i]), i % 4, max_div)
        while div > 1 and (t1 - t0) * fps / div < 2.0:
            div //= 2
        for s in range(div):
            frame = int(round((t0 + (t1 - t0) * s / div) * fps))
            slots.append(_Slot(frame, i, s, div, float(energies[i]), slow))

    if not slots or slots[0].frame > 0:
        slots.insert(0, _Slot(0, -1, 0, 1, 0.0, False))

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
                _Slot(card_start, prev.beat, 0, 1, prev.energy, prev.slow)
            ] + [s for s in cleaned if s.frame > card_start]
    for slot in cleaned:
        if card_seconds > 0 and slot.frame >= card_start:
            slot.card = True

    cuts = []
    toggle = 0
    last_pair = -1
    card_index = 0
    flash_len = max(1, fps // 30)
    for n, slot in enumerate(cleaned):
        end = cleaned[n + 1].frame if n + 1 < len(cleaned) else total
        bar_pos = slot.beat % 4 if slot.beat >= 0 else 0
        hot = (not slot.slow) and slot.energy >= 0.62 and slot.div > 1
        downbeat = slot.beat >= 0 and bar_pos == 0 and slot.sub == 0
        flash = 0
        flash_color = rng.randrange(3)
        if slot.slow and slot.sub == 0 and slot.beat >= 0:
            flash = flash_len * 2
        elif downbeat and strobe and slot.energy >= 0.3:
            flash = flash_len
        seed_value = rng.randrange(1 << 30)

        if slot.beat < 0:
            kind, pair, tint, layout, invert = "blank", 0, "bw", "stack", False
        elif slot.card:
            kind, layout, invert, tint = "card", "card", False, "bw"
            pair = card_pairs[card_index % len(card_pairs)]
            card_index += 1
            flash = flash_len * 2 if slot.sub == 0 else 0
        elif strobe and bar_pos == 3 and slot.energy >= 0.62 and not slot.slow and slot.div > 1:
            kind, pair, tint, layout, invert = "strobe", 0, "bw", "stack", False
        else:
            kind = "photo" if toggle % 2 == 0 else "text"
            toggle += 1
            pair = rng.choice(pairs)
            if pair == last_pair:
                pair = next((p for p in pairs if p != last_pair), pair)
            last_pair = pair
            tint = rng.choice(tints)
            layout = rng.choice(text_layouts)
            invert = (n % 2 == 1) if hot else (rng.random() < 0.35)
        cuts.append(Cut(slot.frame, end, kind, pair, tint, layout, invert, seed_value,
                        slot.slow, hot, min(flash, max(0, end - slot.frame - 1)), flash_color))
    return cuts
