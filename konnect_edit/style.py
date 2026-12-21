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

TINTS = {
    "bw": (BLACK, (128, 128, 128), WHITE),
    "red": (BLACK, RED, (255, 214, 214)),
    "magenta": (BLACK, MAGENTA, (255, 218, 246)),
}
TINT_CYCLE = ("bw", "red", "bw", "magenta", "red")
LAYOUTS = ("stack", "mix", "giant", "stack", "vertical")

FLASH = (WHITE, RED, MAGENTA)
STROBE = ((BLACK, RED), (WHITE, BLACK), (BLACK, MAGENTA), (RED, BLACK), (BLACK, WHITE), (MAGENTA, BLACK))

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
