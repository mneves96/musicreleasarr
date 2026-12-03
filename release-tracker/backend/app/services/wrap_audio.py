"""Extrait un aperçu audio d'une piste Navidrome - utilise comme musique de
fond des slides du Wrap (voir routers/wrap.py), joue en boucle cote frontend
tant qu'un slide reste affiche (navigation au tap, pas de defilement
chronometre - voir WrapStoryPlayer.tsx). ffmpeg lit directement l'URL de
streaming Navidrome (services/navidrome.py:stream_url), pas besoin de
telecharger la piste entiere avant de la couper."""

import subprocess

PREVIEW_DURATION_S = 25


def pick_start_offset(duration_s: float | None) -> int:
    """Un tiers du morceau (evite les intros silencieuses/parlees), plafonne
    a 30s pour ne pas tomber trop pres de la fin sur un titre long."""
    if not duration_s or duration_s <= PREVIEW_DURATION_S:
        return 0
    return min(30, max(0, int(duration_s // 3)))


def make_preview_clip(stream_url: str, start_s: int) -> bytes:
    # Fondu d'entree seulement - PAS de fondu de sortie : le clip boucle cote
    # frontend (<audio loop>) tant que le slide est affiche, un fondu final
    # laisserait un silence avant chaque redemarrage de boucle.
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start_s), "-i", stream_url, "-t", str(PREVIEW_DURATION_S),
        "-af", "afade=t=in:d=1",
        "-vn", "-f", "mp3", "-b:a", "128k", "pipe:1",
    ]
    result = subprocess.run(cmd, capture_output=True, timeout=30)
    if result.returncode != 0 or not result.stdout:
        raise RuntimeError(f"ffmpeg a échoué (code {result.returncode}) : {result.stderr.decode(errors='replace')[-500:]}")
    return result.stdout
