"""Rendu de la video "Wrap" (bilan d'ecoute façon Spotify Wrapped) a partir
des stats calculees par wrap_stats.collect_period_stats. Rendu image par
image avec Pillow (degrade + typographie animee), pipe en RGB brut vers un
process ffmpeg plutot que d'ecrire des centaines de PNG sur disque - pas de
navigateur headless, trop lourd pour ce besoin. Pas de bande son (hors
scope). Format portrait 1080x1920 ("story"), ~30s au total."""

import logging
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

logger = logging.getLogger(__name__)

WIDTH, HEIGHT = 1080, 1920
FPS = 30
FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

WHITE = (255, 255, 255, 255)
WHITE_DIM = (255, 255, 255, 170)

# Chaque slide a sa propre paire de couleurs de degrade (haut -> bas) + sa
# couleur d'accent pour les chiffres/elements mis en avant - palette propre
# au projet (volontairement differente du vert Spotify).
PALETTES = [
    {"top": (35, 7, 69), "bottom": (120, 20, 90), "accent": (255, 94, 184)},
    {"top": (10, 20, 70), "bottom": (70, 10, 120), "accent": (124, 158, 255)},
    {"top": (60, 10, 50), "bottom": (150, 40, 20), "accent": (255, 158, 68)},
    {"top": (8, 40, 60), "bottom": (10, 100, 110), "accent": (82, 230, 210)},
    {"top": (70, 15, 40), "bottom": (160, 30, 60), "accent": (255, 110, 130)},
    {"top": (20, 10, 60), "bottom": (90, 20, 130), "accent": (200, 140, 255)},
    {"top": (25, 8, 55), "bottom": (110, 15, 95), "accent": (255, 94, 184)},
]
RANK_COLORS = [(255, 94, 184, 255), (124, 158, 255, 255), (82, 230, 210, 255)]

STRINGS = {
    "fr": {
        "your_wrap": "Ton Wrap",
        "plays_title": "Écoutes totales",
        "minutes_title": "Temps d'écoute estimé",
        "minutes_sub": lambda h: f"soit environ {h} heures",
        "artists_title": "Tes artistes du moment",
        "track_title": "Ton morceau en boucle",
        "album_title": "Ton album du moment",
        "outro_title": "C'est un wrap !",
        "outro_sub": lambda n: f"{n} artistes différents découverts ou redécouverts",
        "playlist_ready": "Ta playlist t'attend sur Navidrome",
        "plays_suffix": "écoutes",
    },
    "en": {
        "your_wrap": "Your Wrap",
        "plays_title": "Total plays",
        "minutes_title": "Estimated listening time",
        "minutes_sub": lambda h: f"that's about {h} hours",
        "artists_title": "Your artists of the moment",
        "track_title": "Your most played track",
        "album_title": "Your album of the moment",
        "outro_title": "That's a wrap!",
        "outro_sub": lambda n: f"{n} different artists discovered or rediscovered",
        "playlist_ready": "Your playlist is ready on Navidrome",
        "plays_suffix": "plays",
    },
}


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / name), size)


def _ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


FADE_FRACTION = 0.12


def _slide_alpha(progress: float) -> float:
    if progress < FADE_FRACTION:
        return _ease_out_cubic(progress / FADE_FRACTION)
    if progress > 1 - FADE_FRACTION:
        return _ease_out_cubic((1 - progress) / FADE_FRACTION)
    return 1.0


def _background(top: tuple[int, int, int], bottom: tuple[int, int, int], accent: tuple[int, int, int]) -> Image.Image:
    """Degrade vertical (numpy, rapide) + une tache de lumiere adoucie (flou
    gaussien) pour donner un peu de profondeur plutot qu'un aplat uniforme."""
    ramp = np.linspace(0, 1, HEIGHT).reshape(HEIGHT, 1, 1)
    top_arr, bottom_arr = np.array(top).reshape(1, 1, 3), np.array(bottom).reshape(1, 1, 3)
    gradient = (top_arr * (1 - ramp) + bottom_arr * ramp).astype(np.uint8)
    gradient = np.repeat(gradient, WIDTH, axis=1)
    bg = Image.fromarray(gradient, mode="RGB").convert("RGBA")

    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse([WIDTH * 0.1, -HEIGHT * 0.15, WIDTH * 0.9, HEIGHT * 0.35], fill=(*accent, 70))
    glow = glow.filter(ImageFilter.GaussianBlur(140))
    bg.paste(glow, (0, 0), glow)
    return bg


def _render_slide(background: Image.Image, draw_fn, progress: float) -> Image.Image:
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw_fn(draw, progress)

    alpha = _slide_alpha(progress)
    if alpha < 1.0:
        r, g, b, a = overlay.split()
        a = a.point(lambda v: int(v * alpha))
        overlay = Image.merge("RGBA", (r, g, b, a))

    frame = background.copy()
    frame.paste(overlay, (0, 0), overlay)
    return frame.convert("RGB")


def _fmt_number(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def _truncate(text: str, max_chars: int) -> str:
    return text if len(text) <= max_chars else text[: max_chars - 1].rstrip() + "…"


def _draw_intro(draw: ImageDraw.ImageDraw, progress: float, period_label: str, s: dict, accent) -> None:
    rise = int((1 - _ease_out_cubic(min(progress / 0.3, 1))) * 50)
    draw.text((WIDTH / 2, 820 + rise), s["your_wrap"], font=_font("Poppins-SemiBold.ttf", 72), fill=WHITE, anchor="mm")
    draw.text(
        (WIDTH / 2, 940 + rise), period_label, font=_font("Poppins-Bold.ttf", 110), fill=accent, anchor="mm"
    )
    draw.text((WIDTH / 2, HEIGHT - 140), "MusicReleasarr", font=_font("Poppins-Regular.ttf", 38), fill=WHITE_DIM, anchor="mm")


def _draw_big_number(draw: ImageDraw.ImageDraw, progress: float, value: int, title: str, sub: str | None, accent) -> None:
    count_progress = _ease_out_cubic(min(progress / 0.55, 1))
    current = int(round(value * count_progress))
    draw.text((WIDTH / 2, 760), title, font=_font("Poppins-SemiBold.ttf", 60), fill=WHITE, anchor="mm")
    draw.text((WIDTH / 2, 950), _fmt_number(current), font=_font("Poppins-Bold.ttf", 150), fill=accent, anchor="mm")
    if sub:
        draw.text((WIDTH / 2, 1120), sub, font=_font("Poppins-Regular.ttf", 44), fill=WHITE_DIM, anchor="mm")


def _draw_ranked_list(draw: ImageDraw.ImageDraw, progress: float, title: str, lines: list[str], accent) -> None:
    draw.text((WIDTH / 2, 280), title, font=_font("Poppins-SemiBold.ttf", 60), fill=WHITE, anchor="mm")
    font_rank = _font("Poppins-Bold.ttf", 54)
    font_line = _font("Poppins-SemiBold.ttf", 48)
    for i, line in enumerate(lines):
        reveal_start = 0.08 + i * 0.16
        item_progress = _ease_out_cubic(max(0.0, min((progress - reveal_start) / 0.25, 1.0)))
        if item_progress <= 0:
            continue
        slide_x = int((1 - item_progress) * 220)
        y = 520 + i * 230
        cx = 150 - slide_x
        color = RANK_COLORS[i % len(RANK_COLORS)] if i < 3 else (*accent, 255)
        draw.ellipse([cx - 55, y - 55, cx + 55, y + 55], fill=color)
        draw.text((cx, y), str(i + 1), font=font_rank, fill=WHITE, anchor="mm")
        draw.text((260 - slide_x, y), _truncate(line, 26), font=font_line, fill=WHITE, anchor="lm")


def _draw_spotlight(draw: ImageDraw.ImageDraw, progress: float, title: str, main: str, sub: str, badge: str, accent) -> None:
    rise = int((1 - _ease_out_cubic(min(progress / 0.3, 1))) * 50)
    draw.text((WIDTH / 2, 560 + rise), title, font=_font("Poppins-SemiBold.ttf", 58), fill=WHITE, anchor="mm")
    draw.text((WIDTH / 2, 760 + rise), _truncate(main, 22), font=_font("Poppins-Bold.ttf", 86), fill=accent, anchor="mm")
    draw.text((WIDTH / 2, 870 + rise), _truncate(sub, 28), font=_font("Poppins-Regular.ttf", 48), fill=WHITE_DIM, anchor="mm")

    badge_progress = _ease_out_cubic(max(0.0, min((progress - 0.35) / 0.3, 1.0)))
    if badge_progress > 0:
        scale = 0.6 + 0.4 * badge_progress
        w, h = int(420 * scale), int(100 * scale)
        cx, cy = WIDTH / 2, 1050
        draw.rounded_rectangle([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], radius=h / 2, fill=(255, 255, 255, 235))
        draw.text((cx, cy), badge, font=_font("Poppins-SemiBold.ttf", int(38 * scale)), fill=(20, 10, 30, 255), anchor="mm")


def _draw_outro(draw: ImageDraw.ImageDraw, progress: float, title: str, sub: str, cta: str | None, accent) -> None:
    rise = int((1 - _ease_out_cubic(min(progress / 0.3, 1))) * 50)
    draw.text((WIDTH / 2, 820 + rise), title, font=_font("Poppins-Bold.ttf", 86), fill=accent, anchor="mm")
    draw.text((WIDTH / 2, 940 + rise), sub, font=_font("Poppins-Regular.ttf", 42), fill=WHITE_DIM, anchor="mm")
    if cta:
        cta_progress = _ease_out_cubic(max(0.0, min((progress - 0.4) / 0.3, 1.0)))
        if cta_progress > 0:
            draw.text((WIDTH / 2, 1120), cta, font=_font("Poppins-SemiBold.ttf", 46), fill=(255, 255, 255, int(255 * cta_progress)), anchor="mm")
    draw.text((WIDTH / 2, HEIGHT - 140), "MusicReleasarr", font=_font("Poppins-Regular.ttf", 38), fill=WHITE_DIM, anchor="mm")


def _build_slides(stats: dict, period_label: str, lang: str) -> list[tuple[float, dict, object]]:
    s = STRINGS.get(lang, STRINGS["en"])
    top_artists = stats["top_artists"] or []
    top_tracks = stats["top_tracks"] or []
    top_albums = stats["top_albums"] or []
    hours = round(stats["total_minutes"] / 60)

    slides: list[tuple[float, dict, object]] = [
        (4.0, PALETTES[0], lambda d, p, pal=PALETTES[0]: _draw_intro(d, p, period_label, s, pal["accent"])),
        (
            3.5,
            PALETTES[1],
            lambda d, p, pal=PALETTES[1]: _draw_big_number(
                d, p, stats["total_plays"], s["plays_title"], None, pal["accent"]
            ),
        ),
        (
            3.5,
            PALETTES[2],
            lambda d, p, pal=PALETTES[2]: _draw_big_number(
                d, p, stats["total_minutes"], s["minutes_title"], s["minutes_sub"](hours), pal["accent"]
            ),
        ),
    ]

    if top_artists:
        lines = [f"{a['name']} · {a['plays']} {s['plays_suffix']}" for a in top_artists[:5]]
        slides.append(
            (4.5, PALETTES[3], lambda d, p, pal=PALETTES[3]: _draw_ranked_list(d, p, s["artists_title"], lines, pal["accent"]))
        )
    if top_tracks:
        t = top_tracks[0]
        slides.append(
            (
                4.0,
                PALETTES[4],
                lambda d, p, pal=PALETTES[4]: _draw_spotlight(
                    d, p, s["track_title"], t["track"], t["artist"], f"{t['plays']} {s['plays_suffix']}", pal["accent"]
                ),
            )
        )
    if top_albums:
        al = top_albums[0]
        slides.append(
            (
                4.0,
                PALETTES[5],
                lambda d, p, pal=PALETTES[5]: _draw_spotlight(
                    d, p, s["album_title"], al["album"], al["artist"], f"{al['plays']} {s['plays_suffix']}", pal["accent"]
                ),
            )
        )

    slides.append(
        (
            4.5,
            PALETTES[6],
            lambda d, p, pal=PALETTES[6]: _draw_outro(
                d, p, s["outro_title"], s["outro_sub"](stats["distinct_artists"]), s["playlist_ready"], pal["accent"]
            ),
        )
    )
    return slides


def generate_wrap_video(stats: dict, period_label: str, lang: str, output_path: str) -> None:
    slides = _build_slides(stats, period_label, lang)

    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-",
        "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", output_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    try:
        for duration_s, palette, draw_fn in slides:
            background = _background(palette["top"], palette["bottom"], palette["accent"])
            n_frames = max(1, int(duration_s * FPS))
            for i in range(n_frames):
                progress = i / (n_frames - 1) if n_frames > 1 else 1.0
                frame = _render_slide(background, draw_fn, progress)
                proc.stdin.write(np.array(frame).tobytes())
    finally:
        proc.stdin.close()
        stderr = proc.stderr.read() if proc.stderr else b""
        returncode = proc.wait()
        if returncode != 0:
            logger.error("ffmpeg a échoué (code %s) : %s", returncode, stderr.decode(errors="replace")[-2000:])
            raise RuntimeError(f"ffmpeg a échoué (code {returncode})")
