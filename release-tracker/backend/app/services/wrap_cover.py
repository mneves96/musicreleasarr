"""Genere une pochette (degrade uni, meme palette que les slides - voir
GRADIENTS dans WrapStoryPlayer.tsx) pour la playlist Navidrome creee par un
Wrap. ffmpeg seul suffit (filtre lavfi "gradients"), pas besoin de
Pillow/numpy juste pour ça - voir navidrome.upload_playlist_image."""

import subprocess

SIZE = 600
TOP_COLOR = "0x230745"
BOTTOM_COLOR = "0x78145a"


def generate_cover_image() -> bytes:
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"gradients=s={SIZE}x{SIZE}:c0={TOP_COLOR}:c1={BOTTOM_COLOR}:x0=0:y0=0:x1={SIZE}:y1={SIZE}",
        "-frames:v", "1", "-f", "mjpeg", "pipe:1",
    ]
    result = subprocess.run(cmd, capture_output=True, timeout=15)
    if result.returncode != 0 or not result.stdout:
        raise RuntimeError(f"ffmpeg a échoué (code {result.returncode}) : {result.stderr.decode(errors='replace')[-500:]}")
    return result.stdout
