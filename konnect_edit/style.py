import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
RED = (255, 18, 40)
MAGENTA = (255, 0, 204)

PAIRS = (
    (BLACK, WHITE),
    (WHITE, BLACK),
    (RED, BLACK),
    (BLACK, RED),
    (MAGENTA, BLACK),
    (BLACK, MAGENTA),
    (RED, WHITE),
    (WHITE, RED),
)
CARD_PAIRS = (0, 2, 1, 3)

TINTS = {"bw": WHITE, "red": RED, "magenta": MAGENTA}
TINT_POOL = ("bw", "bw", "red", "magenta", "red")

FLASH = (WHITE, RED, MAGENTA)
STROBE = (WHITE, BLACK, RED, BLACK, MAGENTA, BLACK, WHITE, RED)

@dataclass(frozen=True)
class Look:
    name: str
    tints: tuple
    pairs: tuple
    layouts: tuple


LOOKS = (
    Look("classic", TINT_POOL, tuple(range(len(PAIRS))), ("stack", "mix", "stack", "mix", "vertical")),
    Look("blood", ("red", "red", "bw", "magenta"), (0, 2, 3, 6, 7), ("stack", "stack", "mix")),
    Look("neon", ("magenta", "magenta", "bw", "red"), (0, 4, 5, 1), ("mix", "vertical")),
    Look("mono", ("bw", "bw", "bw", "red"), (0, 1, 0, 1, 3, 2), ("vertical", "stack", "mix")),
)
MOTIONS = ("shake", "punch", "push")
ENTRANCES = ("swing", "rise", "spin")

FONT_DIR = Path(__file__).resolve().parent / "assets" / "fonts"
FACES = {
    "sans": ("Unbounded-Variable.ttf", 900),
    "serif": ("PlayfairDisplay-Italic-Variable.ttf", 900),
    "narrow": ("SofiaSansExtraCondensed-Variable.ttf", 900),
    "slant": ("SofiaSansExtraCondensed-Italic-Variable.ttf", 900),
}


@lru_cache(maxsize=512)
def font(face, size):
    name, weight = FACES[face]
    loaded = ImageFont.truetype(str(FONT_DIR / name), size)
    loaded.set_variation_by_axes([weight])
    return loaded


@dataclass
class Copy:
    headline: str = "KONNECT"
    artist: str = "ШАЙНИ, FLOCKAA + 2 SECRET GUESTS"
    city: str = "ПЕРМЬ"
    date: str = "22.01"
    venue: str = 'CONCERT HALL "СВОБОДА"'
    extra: tuple = ("LIVE",)

    def artists(self):
        return [name for name in re.split(r"\s*[,|;]\s*|\s+(?=\+)", self.artist.strip()) if name]

    def words(self):
        items = [self.headline, *self.artists(), self.city, self.date, *self.extra]
        return [s.strip().upper() for s in items if s and s.strip()]

    def footer(self):
        parts = [p.strip().upper() for p in (self.date, self.venue) if p and p.strip()]
        return "  ".join(parts)
