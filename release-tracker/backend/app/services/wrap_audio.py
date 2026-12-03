"""Extrait un court aperçu audio (quelques secondes, avec fondu) d'une piste
Navidrome - utilise pour la musique de fond des slides du Wrap (voir
routers/wrap.py). ffmpeg lit directement l'URL de streaming Navidrome
(services/navidrome.py:stream_url), pas besoin de telecharger la piste
entiere avant de la couper."""

import subprocess

PREVIEW_DURATION_S = 15
FADE_OUT_START_S = PREVIEW_DURATION_S - 1.5


def pick_start_offset(duration_s: float | None) -> int:
    """Un tiers du morceau (evite les intros silencieuses/parlees), plafonne
    a 30s pour ne pas tomber trop pres de la fin sur un titre long."""
    if not duration_s or duration_s <= PREVIEW_DURATION_S:
        return 0
    return min(30, max(0, int(duration_s // 3)))


def make_preview_clip(stream_url: str, start_s: int) -> bytes:
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start_s), "-i", stream_url, "-t", str(PREVIEW_DURATION_S),
        "-af", f"afade=t=in:d=1,afade=t=out:st={FADE_OUT_START_S}:d=1.5",
        "-vn", "-f", "mp3", "-b:a", "128k", "pipe:1",
    ]
    result = subprocess.run(cmd, capture_output=True, timeout=30)
    if result.returncode != 0 or not result.stdout:
        raise RuntimeError(f"ffmpeg a échoué (code {result.returncode}) : {result.stderr.decode(errors='replace')[-500:]}")
    return result.stdout
