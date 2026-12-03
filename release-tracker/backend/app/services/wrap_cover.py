"""Genere une pochette (degrade uni, meme palette que les slides - voir
GRADIENTS dans WrapStoryPlayer.tsx - avec le nom du wrap en police Geom,
celle utilisee par le reste de l'app - voir frontend/src/index.css) pour la
playlist Navidrome creee par un Wrap. ffmpeg seul suffit (filtres lavfi
"gradients" + "drawtext"), pas besoin de Pillow/numpy juste pour ça - voir
navidrome.upload_playlist_image."""

import subprocess
from pathlib import Path

SIZE = 600
TOP_COLOR = "0x230745"
BOTTOM_COLOR = "0x78145a"
FONT_PATH = Path(__file__).resolve().parent.parent / "assets" / "fonts" / "Geom.ttf"


def _escape_drawtext(text: str) -> str:
    """Echappe les caracteres speciaux du filtre drawtext (voir
    ffmpeg.org/ffmpeg-filters.html#drawtext) - le libelle vient de
    strftime/str(annee), jamais de texte libre, mais mieux vaut rester
    defensif plutot que de supposer qu'il ne contiendra jamais ':'/"'"."""
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def generate_cover_image(label: str) -> bytes:
    title = _escape_drawtext(label)
    brand = _escape_drawtext("MusicReleasarr")
    drawtext = (
        f"drawtext=fontfile='{FONT_PATH}':text='{title}':fontsize=52:fontcolor=white:"
        f"x=(w-text_w)/2:y=(h-text_h)/2-30,"
        f"drawtext=fontfile='{FONT_PATH}':text='{brand}':fontsize=28:fontcolor=white@0.75:"
        f"x=(w-text_w)/2:y=(h-text_h)/2+40"
    )
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"gradients=s={SIZE}x{SIZE}:c0={TOP_COLOR}:c1={BOTTOM_COLOR}:x0=0:y0=0:x1={SIZE}:y1={SIZE}",
        "-vf", drawtext,
        "-frames:v", "1", "-f", "mjpeg", "pipe:1",
    ]
    result = subprocess.run(cmd, capture_output=True, timeout=15)
    if result.returncode != 0 or not result.stdout:
        raise RuntimeError(f"ffmpeg a échoué (code {result.returncode}) : {result.stderr.decode(errors='replace')[-500:]}")
    return result.stdout
