"""Genere une pochette soignee (degrade + halo lumineux + typographie, meme
esprit que le rendu des slides de la story - voir
components/WrapStoryPlayer.tsx) pour la playlist Navidrome creee par un
Wrap, en police Geom (celle du reste de l'app - voir frontend/src/index.css).
Pillow suffit pour une image statique unique, pas besoin de numpy/ffmpeg ici."""

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SIZE = 800
TOP_COLOR = (35, 7, 69)
BOTTOM_COLOR = (120, 20, 90)
ACCENT_COLOR = (255, 94, 184)
FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / "Geom.ttf"), size)


def _background() -> Image.Image:
    """Degrade vertical + tache de lumiere adoucie (flou gaussien) pour
    donner un peu de profondeur plutot qu'un aplat uniforme - meme principe
    que l'ancien rendu video des slides."""
    img = Image.new("RGB", (SIZE, SIZE))
    pixels = img.load()
    for y in range(SIZE):
        t = y / (SIZE - 1)
        row = tuple(round(TOP_COLOR[i] * (1 - t) + BOTTOM_COLOR[i] * t) for i in range(3))
        for x in range(SIZE):
            pixels[x, y] = row
    img = img.convert("RGBA")

    glow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse([SIZE * 0.05, -SIZE * 0.2, SIZE * 0.95, SIZE * 0.45], fill=(*ACCENT_COLOR, 90))
    glow = glow.filter(ImageFilter.GaussianBlur(SIZE // 5))
    img.paste(glow, (0, 0), glow)
    return img


def generate_cover_image(label: str) -> bytes:
    img = _background()
    draw = ImageDraw.Draw(img)

    draw.text((SIZE / 2, SIZE / 2 - 30), label, font=_font(96), fill=(255, 255, 255, 255), anchor="mm")
    draw.text(
        (SIZE / 2, SIZE / 2 + 60), "MusicReleasarr", font=_font(38), fill=(255, 255, 255, 190), anchor="mm"
    )

    buf = BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=92)
    return buf.getvalue()
