"""Genere une pochette (fond uni + typographie, en police Geom - celle du
reste de l'app, voir frontend/src/index.css) pour la playlist Navidrome
creee par un Wrap. La couleur de fond est tiree au hasard parmi les accents
possibles de l'interface MusicReleasarr elle-meme (voir
frontend/src/context/ThemeContext.tsx:ACCENT_COLORS) - valeurs RGB
converties depuis les tokens OKLCH Tailwind reellement utilises par le
frontend (teinte "-600"), pas une couleur arbitraire. Pillow suffit pour une
image statique unique, pas besoin de numpy/ffmpeg ici."""

import random
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZE = 800
FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

# RGB du ton "-600" de chaque accent (meme calcul OKLCH->sRGB que les
# variables CSS --app-accent de index.css), memes 8 noms/ordre que
# ThemeContext.tsx:ACCENT_COLORS.
ACCENT_COLORS = {
    "violet": (127, 34, 254),
    "blue": (21, 93, 252),
    "sky": (0, 132, 209),
    "emerald": (0, 153, 102),
    "amber": (225, 113, 0),
    "rose": (236, 0, 63),
    "pink": (230, 0, 118),
    "indigo": (79, 57, 246),
}


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONT_DIR / "Geom.ttf"), size)
    if bold:
        font.set_variation_by_name("Bold")
    return font


MAX_FONT_SIZE = 150
MIN_FONT_SIZE = 60
MAX_TEXT_WIDTH = SIZE * 0.86


def _fitted_font(draw: ImageDraw.ImageDraw, label: str) -> ImageFont.FreeTypeFont:
    """Plus gros possible sans deborder - "2026" (court) remplit large, un
    libelle de mois ("November 2026", bien plus long) retrecit en
    consequence plutot que de deborder du cadre."""
    size = MAX_FONT_SIZE
    while size > MIN_FONT_SIZE:
        font = _font(size, bold=True)
        width = draw.textbbox((0, 0), label, font=font)[2]
        if width <= MAX_TEXT_WIDTH:
            return font
        size -= 4
    return _font(MIN_FONT_SIZE, bold=True)


def generate_cover_image(label: str, navidrome_username: str | None = None) -> bytes:
    color = random.choice(list(ACCENT_COLORS.values()))
    img = Image.new("RGB", (SIZE, SIZE), color)
    draw = ImageDraw.Draw(img)

    # Decale le libelle principal vers le haut quand un utilisateur est
    # affiche en dessous (wrap "pour" une personne precise - voir
    # routers/wrap.py:_build_playlist), sinon centre comme avant.
    main_y = SIZE / 2 - 50 if navidrome_username else SIZE / 2
    draw.text((SIZE / 2, main_y), label, font=_fitted_font(draw, label), fill=(255, 255, 255), anchor="mm")
    if navidrome_username:
        draw.text(
            (SIZE / 2, main_y + 100), navidrome_username, font=_font(44, bold=True), fill=(255, 255, 255, 220), anchor="mm"
        )

    buf = BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()
