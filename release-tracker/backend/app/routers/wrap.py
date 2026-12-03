"""Genere un "Wrap" (bilan d'ecoute video + playlist Navidrome) sur l'annee
ou le mois calendaire precedent. La generation (recuperation des ecoutes,
rendu video, creation de playlist) prend plusieurs secondes a dizaines de
secondes - deportee en tache de fond (meme patron que
routers/artists.py:_scan_in_background), la ligne existe des la requete
POST avec le statut "generating"."""

import logging
import os

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import DATA_DIR, SessionLocal, get_db
from ..models import Wrap, WrapStatus
from ..schemas import WrapCreateIn, WrapOut
from ..scheduler import get_settings
from ..services import navidrome, wrap_stats, wrap_video

logger = logging.getLogger("dedieufy.wrap")

router = APIRouter(prefix="/api/wrap", tags=["wrap"])

WRAPS_DIR = os.path.join(DATA_DIR, "wraps")
os.makedirs(WRAPS_DIR, exist_ok=True)

PLAYLIST_MATCH_THRESHOLD = 0.75


def _video_path(wrap_id: int) -> str:
    return os.path.join(WRAPS_DIR, f"{wrap_id}.mp4")


def _period_label(wrap: Wrap, language: str) -> str:
    months_fr = [
        "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
        "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre",
    ]
    months_en = [
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    ]
    if wrap.period_type.value == "year":
        return str(wrap.period_start.year)
    months = months_fr if language == "fr" else months_en
    return f"{months[wrap.period_start.month - 1]} {wrap.period_start.year}"


def _build_playlist(settings, stats: dict, label: str) -> str | None:
    """Best-effort : si Navidrome n'est pas configure ou si rien ne matche, le
    wrap reste valide (seule la video compte vraiment), simplement sans
    playlist associee."""
    if not (settings.navidrome_url and settings.navidrome_username and settings.navidrome_password):
        return None

    song_ids = []
    for candidate in stats["playlist_candidates"]:
        try:
            song = navidrome.find_matching_song(
                settings.navidrome_url, settings.navidrome_username, settings.navidrome_password,
                candidate["artist"], candidate["track"],
            )
        except Exception:
            song = None
        if song and song.get("id"):
            song_ids.append(song["id"])

    if not song_ids:
        return None

    try:
        return navidrome.create_playlist(
            settings.navidrome_url, settings.navidrome_username, settings.navidrome_password,
            f"Wrap {label}", song_ids,
        )
    except Exception:
        logger.exception("Échec de création de la playlist Navidrome pour le wrap %s", label)
        return None


def _cleanup_wrap_artifacts(settings, wrap: Wrap) -> None:
    """Supprime la playlist Navidrome et le fichier video d'un wrap existant
    (best-effort) - reutilise a la fois par la suppression et par la
    regeneration d'un wrap deja present pour la meme periode (voir
    create_wrap : une "annee passee" regeneree plus tard dans la meme annee
    ne doit pas laisser une playlist/video orpheline derriere elle)."""
    if wrap.navidrome_playlist_id and settings.navidrome_url and settings.navidrome_username and settings.navidrome_password:
        try:
            navidrome.delete_playlist(
                settings.navidrome_url, settings.navidrome_username, settings.navidrome_password,
                wrap.navidrome_playlist_id,
            )
        except Exception:
            logger.exception("Échec de suppression de la playlist Navidrome du wrap %s", wrap.id)

    path = _video_path(wrap.id)
    if os.path.exists(path):
        os.remove(path)


def _generate_wrap_in_background(wrap_id: int, language: str) -> None:
    with SessionLocal() as db:
        wrap = db.get(Wrap, wrap_id)
        if wrap is None:
            return
        try:
            settings = get_settings(db)
            stats = wrap_stats.collect_period_stats(settings, wrap.period_start, wrap.period_end)
            if stats is None:
                wrap.status = WrapStatus.error
                wrap.error_message = "Aucune écoute trouvée pour cette période."
                db.commit()
                return

            label = _period_label(wrap, language)
            wrap_video.generate_wrap_video(stats, label, language, _video_path(wrap.id))
            wrap.navidrome_playlist_id = _build_playlist(settings, stats, label)
            wrap.video_path = f"{wrap.id}.mp4"
            wrap.stats_json = stats
            wrap.status = WrapStatus.done
            db.commit()
        except Exception as exc:
            logger.exception("Échec de génération du wrap %s", wrap_id)
            wrap.status = WrapStatus.error
            wrap.error_message = f"Échec de génération : {exc}"
            db.commit()


@router.post("", response_model=WrapOut)
def create_wrap(payload: WrapCreateIn, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    settings = get_settings(db)
    if not settings.listenbrainz_username and not (settings.lastfm_username and settings.lastfm_api_key):
        raise HTTPException(422, "Aucun service de scrobbling (Last.fm ou ListenBrainz) n'est configuré")

    start, end = wrap_stats.resolve_period(payload.period_type)

    # Une periode deja generee (typiquement "annee passee" = l'annee en
    # cours, regeneree plus tard avec plus de donnees accumulees) met a jour
    # la ligne existante plutot que d'empiler un doublon dans la liste.
    existing = db.scalar(select(Wrap).where(Wrap.period_type == payload.period_type, Wrap.period_start == start))
    if existing is not None and existing.status == WrapStatus.generating:
        return existing
    if existing is not None:
        _cleanup_wrap_artifacts(settings, existing)
        existing.period_end = end
        existing.status = WrapStatus.generating
        existing.error_message = None
        existing.video_path = None
        existing.navidrome_playlist_id = None
        existing.stats_json = None
        wrap = existing
    else:
        wrap = Wrap(period_type=payload.period_type, period_start=start, period_end=end, status=WrapStatus.generating)
        db.add(wrap)
    db.commit()
    db.refresh(wrap)

    background_tasks.add_task(_generate_wrap_in_background, wrap.id, payload.language)
    return wrap


@router.get("", response_model=list[WrapOut])
def list_wraps(db: Session = Depends(get_db)):
    return db.scalars(select(Wrap).order_by(Wrap.created_at.desc())).all()


@router.get("/{wrap_id}/video")
def get_wrap_video(wrap_id: int, db: Session = Depends(get_db)):
    wrap = db.get(Wrap, wrap_id)
    if wrap is None or wrap.status != WrapStatus.done or not wrap.video_path:
        raise HTTPException(404, "Vidéo introuvable")
    path = _video_path(wrap_id)
    if not os.path.exists(path):
        raise HTTPException(404, "Vidéo introuvable")
    return FileResponse(path, media_type="video/mp4")


@router.delete("/{wrap_id}")
def delete_wrap(wrap_id: int, db: Session = Depends(get_db)):
    wrap = db.get(Wrap, wrap_id)
    if wrap is None:
        raise HTTPException(404, "Wrap introuvable")

    _cleanup_wrap_artifacts(get_settings(db), wrap)

    db.delete(wrap)
    db.commit()
    return {"ok": True}
