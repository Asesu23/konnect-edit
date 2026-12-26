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
    (MAGENTA, WHITE),
    (WHITE, MAGENTA),
)
CARD_PAIRS = (0, 2, 1, 3)

TINTS = {
    "bw": (BLACK, (128, 128, 128), WHITE),
    "red": (BLACK, RED, (255, 214, 214)),
    "magenta": (BLACK, MAGENTA, (255, 218, 246)),
}
ENTRANCES = ("swing", "rise", "spin")

STROBE = ((BLACK, RED), (WHITE, BLACK), (BLACK, MAGENTA), (RED, BLACK), (BLACK, WHITE), (MAGENTA, BLACK))

@dataclass(frozen=True)
class Look:
    name: str
    pairs: tuple
    tints: tuple
    layouts: tuple
    hook_pairs: tuple
    flash: tuple
    frame: str
    text_first: bool = False
    hook_shift: int = 0


LOOKS = (
    Look("blood", (2, 3, 6, 7), ("red", "red", "bw"), ("stack", "mix"),
         ((BLACK, RED), (RED, BLACK), (WHITE, RED)), (RED, WHITE, RED), "full"),
    Look("neon", (4, 5, 8, 9), ("bw",), ("vertical", "giant", "vertical"),
         ((MAGENTA, BLACK), (BLACK, MAGENTA), (MAGENTA, WHITE)), (MAGENTA, WHITE, MAGENTA), "bars",
         text_first=True, hook_shift=2),
    Look("mono", (0, 1, 0, 1, 3), ("bw", "bw", "red"), ("giant", "mix", "stack"),
         ((WHITE, BLACK), (BLACK, WHITE), (BLACK, RED)), (WHITE, RED, WHITE), "split",
         hook_shift=1),
)


def look_for(seed):
    return LOOKS[seed % len(LOOKS)]


FONT_DIR = Path(__file__).resolve().parent / "assets" / "fonts"
FACES = {
    "sans": ("Unbounded-Variable.ttf", 900),
    "serif": ("PT_Serif-Web-Bold.ttf", None),
}


@lru_cache(maxsize=512)
def font(face, size):
    name, weight = FACES[face]
    loaded = ImageFont.truetype(str(FONT_DIR / name), size)
    if weight:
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

    def hashtags(self):
        names = [self.city, self.headline, *(a for a in self.artists() if not a.startswith("+"))]
        found = []
        for name in (*names, "концерт", "live"):
            tag = re.sub(r"\W+", "", name.lower())
            if tag and tag not in found:
                found.append(tag)
        return " ".join("#" + tag for tag in found)

    def caption(self):
        head = ", ".join(p.strip().upper() for p in (self.headline, self.city, self.date) if p and p.strip())
        lines = [head, self.artist.strip(), self.venue.strip()]
        return "\n".join([line for line in lines if line] + ["", self.hashtags()])

    def hook_words(self):
        return [s.strip().upper() for s in (self.headline, self.city, self.date) if s and s.strip()]

    def footer(self):
        return [p.strip().upper() for p in (self.date, self.venue) if p and p.strip()]
