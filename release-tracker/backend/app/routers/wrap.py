"""Genere un "Wrap" (bilan d'ecoute interactif + playlist Navidrome) sur
l'annee ou le mois calendaire precedent. La generation (recuperation des
ecoutes, pochettes/photos, matching Navidrome, playlist) prend plusieurs
secondes a dizaines de secondes - deportee en tache de fond (meme patron que
routers/artists.py:_scan_in_background), la ligne existe des la requete POST
avec le statut "generating". Le rendu (story interactive, pas de video) est
entierement cote frontend a partir de stats_json - voir
components/WrapStoryPlayer.tsx."""

import logging
import os

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import DATA_DIR, SessionLocal, get_db
from ..models import NavidromeUserMapping, Wrap, WrapStatus
from ..schemas import WrapCreateIn, WrapOut
from ..scheduler import get_settings
from ..services import deezer, navidrome, wrap_audio, wrap_cover, wrap_stats

logger = logging.getLogger("dedieufy.wrap")

router = APIRouter(prefix="/api/wrap", tags=["wrap"])

PREVIEWS_DIR = os.path.join(DATA_DIR, "wrap_previews")
os.makedirs(PREVIEWS_DIR, exist_ok=True)


def _navidrome_ready(settings) -> bool:
    return bool(settings.navidrome_url and settings.navidrome_username and settings.navidrome_password)


def _resolve_song(settings, cache: dict[tuple[str, str], dict | None], artist: str, track: str) -> dict | None:
    key = (artist, track)
    if key in cache:
        return cache[key]
    song = None
    if _navidrome_ready(settings):
        try:
            song = navidrome.find_matching_song(
                settings.navidrome_url, settings.navidrome_username, settings.navidrome_password, artist, track
            )
        except Exception:
            song = None
    cache[key] = song
    return song


def _cover_art_url(cover_art_id: str | None) -> str | None:
    if not cover_art_id:
        return None
    return f"/api/navidrome/cover-art/{cover_art_id}"


def _deezer_artist_image(name: str) -> str | None:
    """Repli quand l'artiste n'est pas (encore) dans la bibliotheque
    Navidrome possedee - Deezer est public, sans cle, mais moins fiable
    qu'une vraie pochette locale (faux-positifs possibles sur un nom
    courant) : utilise seulement en dernier recours."""
    try:
        match = deezer.search_artist(name)
        return (match or {}).get("picture_xl")
    except Exception:
        return None


def _deezer_album_image(artist_name: str, album_title: str) -> str | None:
    try:
        artist_match = deezer.search_artist(artist_name)
        if not artist_match:
            return None
        albums = deezer.get_artist_albums(artist_match["id"])
        album_match = deezer.find_matching_album(albums, album_title)
        return (album_match or {}).get("cover_xl")
    except Exception:
        return None


def _enrich_media(settings, stats: dict) -> dict[tuple[str, str], dict | None]:
    """Enrichit stats["top_artists"/"top_tracks"/"top_albums"] EN PLACE avec
    image_url et song_id - best-effort, champs a None si rien ne matche (le
    frontend degrade gracieusement, slide sans photo/sans musique). Renvoie
    le cache de matching utilise, reutilise ensuite par _build_playlist pour
    ne pas rechercher deux fois les memes pistes.

    Images resolues en priorite via la pochette Navidrome (coverArt) des
    morceaux/albums/artistes matches - la bibliotheque reellement possedee
    par l'utilisateur, plus fiable qu'une source externe. Mais un artiste/
    album ecoute (ListenBrainz/Last.fm) n'est pas forcement possede/indexe
    dans Navidrome : repli sur Deezer (public, sans cle) quand Navidrome ne
    trouve rien, plutot que de laisser le slide sans aucune image."""
    song_cache: dict[tuple[str, str], dict | None] = {}

    for artist in stats["top_artists"]:
        artist["image_url"] = None
        if _navidrome_ready(settings):
            try:
                found = navidrome.find_matching_artist(
                    settings.navidrome_url, settings.navidrome_username, settings.navidrome_password, artist["name"]
                )
                artist["image_url"] = _cover_art_url((found or {}).get("coverArt"))
            except Exception:
                pass
        if not artist["image_url"]:
            artist["image_url"] = _deezer_artist_image(artist["name"])

    for track in stats["top_tracks"]:
        song = _resolve_song(settings, song_cache, track["artist"], track["track"])
        track["song_id"] = song.get("id") if song else None
        track["image_url"] = _cover_art_url((song or {}).get("coverArt"))
        if not track["image_url"]:
            # Pas d'album connu pour un top titre (voir wrap_stats.py) - repli
            # sur la photo de l'artiste plutot qu'une recherche d'album a l'aveugle.
            track["image_url"] = _deezer_artist_image(track["artist"])

    for album in stats["top_albums"]:
        # "top_track" (voir wrap_stats.py) = piste la plus jouee de CET album
        # precisement, pas juste une piste quelconque du meme artiste - sert
        # aussi de musique de fond pour les slides "album du moment".
        song = _resolve_song(settings, song_cache, album["artist"], album["top_track"]) if album.get("top_track") else None
        album["song_id"] = song.get("id") if song else None
        album["image_url"] = _cover_art_url((song or {}).get("coverArt"))

        if not album["image_url"] and _navidrome_ready(settings):
            try:
                found = navidrome.find_matching_album(
                    settings.navidrome_url, settings.navidrome_username, settings.navidrome_password,
                    album["artist"], album["album"],
                )
                album["image_url"] = _cover_art_url((found or {}).get("coverArt"))
            except Exception:
                pass

        if not album["image_url"]:
            album["image_url"] = _deezer_album_image(album["artist"], album["album"])

    return song_cache


def _build_playlist(
    settings, stats: dict, label: str, song_cache: dict[tuple[str, str], dict | None], navidrome_username: str | None
) -> str | None:
    """Best-effort : si Navidrome n'est pas configure ou si rien ne matche, le
    wrap reste valide (l'experience interactive compte a elle seule),
    simplement sans playlist associee. navidrome_username (utilisateur POUR
    QUI le wrap a ete genere, voir NavidromeUserMapping - distinct du compte
    admin stocke dans les Reglages qui cree techniquement la playlist, voir
    plus bas) aligne le nom et la pochette sur cette personne quand choisi."""
    if not _navidrome_ready(settings):
        return None

    song_ids = []
    for candidate in stats["playlist_candidates"]:
        song = _resolve_song(settings, song_cache, candidate["artist"], candidate["track"])
        if song and song.get("id"):
            song_ids.append(song["id"])

    if not song_ids:
        return None

    playlist_name = f"Wrap {navidrome_username} {label}" if navidrome_username else f"Wrap {label}"
    try:
        playlist_id = navidrome.create_playlist(
            settings.navidrome_url, settings.navidrome_username, settings.navidrome_password,
            playlist_name, song_ids,
        )
    except Exception:
        logger.exception("Échec de création de la playlist Navidrome pour le wrap %s", label)
        return None

    if playlist_id:
        # Best-effort pour les deux etapes suivantes - ni l'une ni l'autre
        # n'empeche le wrap d'etre valide si elles echouent.

        # Aucune des deux API Navidrome ne permet de creer une playlist "en
        # tant que" un autre utilisateur (verifie dans son code source) - la
        # playlist appartient toujours au compte admin stocke dans les
        # Reglages. La rendre publique est le seul moyen que les autres
        # utilisateurs Navidrome (dont celui choisi ici) la voient.
        try:
            navidrome.set_playlist_public(
                settings.navidrome_url, settings.navidrome_username, settings.navidrome_password, playlist_id
            )
        except Exception:
            logger.exception("Échec du passage en public de la playlist du wrap %s", label)

        try:
            navidrome.upload_playlist_image(
                settings.navidrome_url, settings.navidrome_username, settings.navidrome_password,
                playlist_id, wrap_cover.generate_cover_image(label, navidrome_username),
            )
        except Exception:
            logger.exception("Échec d'envoi de la pochette pour la playlist du wrap %s", label)

    return playlist_id


def _cleanup_wrap_artifacts(settings, wrap: Wrap) -> None:
    """Supprime la playlist Navidrome d'un wrap existant (best-effort) -
    reutilise a la fois par la suppression et par la regeneration d'un wrap
    deja present pour la meme periode (voir create_wrap : une "annee passee"
    regeneree plus tard dans la meme annee ne doit pas laisser de playlist
    orpheline derriere elle). Les extraits audio sous PREVIEWS_DIR sont
    partages entre wraps (cles par song_id) - jamais nettoyes ici."""
    if wrap.navidrome_playlist_id and _navidrome_ready(settings):
        try:
            navidrome.delete_playlist(
                settings.navidrome_url, settings.navidrome_username, settings.navidrome_password,
                wrap.navidrome_playlist_id,
            )
        except Exception:
            logger.exception("Échec de suppression de la playlist Navidrome du wrap %s", wrap.id)


def _period_label(wrap: Wrap) -> str:
    """Juste pour le nom de la playlist Navidrome (toujours en anglais,
    comme le reste des noms d'objets crees cote backend) - le libelle
    affiche a l'utilisateur est calcule cote frontend (locale-aware, voir
    WrapStoryPlayer.tsx) a partir de period_start/period_type."""
    if wrap.period_type.value == "year":
        return str(wrap.period_start.year)
    return wrap.period_start.strftime("%B %Y")


def _generate_wrap_in_background(wrap_id: int) -> None:
    with SessionLocal() as db:
        wrap = db.get(Wrap, wrap_id)
        if wrap is None:
            return
        try:
            settings = get_settings(db)

            listenbrainz_override = None
            if wrap.navidrome_username:
                mapping = (
                    db.query(NavidromeUserMapping)
                    .filter(NavidromeUserMapping.navidrome_username == wrap.navidrome_username)
                    .first()
                )
                listenbrainz_override = mapping.listenbrainz_username if mapping else None

            stats = wrap_stats.collect_period_stats(settings, wrap.period_start, wrap.period_end, listenbrainz_override)
            if stats is None:
                wrap.status = WrapStatus.error
                wrap.error_message = "Aucune écoute trouvée pour cette période."
                db.commit()
                return

            song_cache = _enrich_media(settings, stats)
            label = _period_label(wrap)
            wrap.navidrome_playlist_id = _build_playlist(settings, stats, label, song_cache, wrap.navidrome_username)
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

    if payload.navidrome_username:
        mapping = (
            db.query(NavidromeUserMapping)
            .filter(NavidromeUserMapping.navidrome_username == payload.navidrome_username)
            .first()
        )
        if mapping is None or not mapping.listenbrainz_username:
            raise HTTPException(
                422, f"Aucun compte ListenBrainz associé à {payload.navidrome_username} - à faire dans Réglages"
            )
    elif not settings.listenbrainz_username and not (settings.lastfm_username and settings.lastfm_api_key):
        raise HTTPException(422, "Aucun service de scrobbling (ListenBrainz ou Last.fm) n'est configuré")

    start, end = wrap_stats.resolve_period(payload.period_type)

    # Une periode deja generee (typiquement "annee passee" = l'annee en
    # cours, regeneree plus tard avec plus de donnees accumulees) met a jour
    # la ligne existante plutot que d'empiler un doublon dans la liste - deux
    # utilisateurs Navidrome differents ont chacun leur propre wrap pour la
    # meme periode (navidrome_username fait partie de la cle).
    existing = db.scalar(
        select(Wrap).where(
            Wrap.period_type == payload.period_type,
            Wrap.period_start == start,
            Wrap.navidrome_username == payload.navidrome_username
            if payload.navidrome_username
            else Wrap.navidrome_username.is_(None),
        )
    )
    if existing is not None and existing.status == WrapStatus.generating:
        return existing
    if existing is not None:
        _cleanup_wrap_artifacts(settings, existing)
        existing.period_end = end
        existing.status = WrapStatus.generating
        existing.error_message = None
        existing.navidrome_playlist_id = None
        existing.stats_json = None
        wrap = existing
    else:
        wrap = Wrap(
            period_type=payload.period_type, period_start=start, period_end=end, status=WrapStatus.generating,
            navidrome_username=payload.navidrome_username,
        )
        db.add(wrap)
    db.commit()
    db.refresh(wrap)

    background_tasks.add_task(_generate_wrap_in_background, wrap.id)
    return wrap


@router.get("", response_model=list[WrapOut])
def list_wraps(db: Session = Depends(get_db)):
    return db.scalars(select(Wrap).order_by(Wrap.created_at.desc())).all()


@router.get("/preview-audio")
def preview_audio(song_id: str = Query(...), db: Session = Depends(get_db)):
    """Extrait audio (~15s, avec fondu) d'une piste Navidrome, utilise comme
    musique de fond d'un slide de la story (voir WrapStoryPlayer.tsx). Mis en
    cache sur disque par song_id (une meme piste peut revenir dans plusieurs
    wraps) - voir services/wrap_audio.py pour l'extraction elle-meme."""
    settings = get_settings(db)
    if not _navidrome_ready(settings):
        raise HTTPException(422, "Navidrome n'est pas configuré")

    cache_path = os.path.join(PREVIEWS_DIR, f"{song_id}.mp3")
    if os.path.exists(cache_path):
        with open(cache_path, "rb") as f:
            return Response(content=f.read(), media_type="audio/mpeg")

    song = navidrome.get_song(settings.navidrome_url, settings.navidrome_username, settings.navidrome_password, song_id)
    if song is None:
        raise HTTPException(404, "Piste introuvable")

    url = navidrome.stream_url(settings.navidrome_url, settings.navidrome_username, settings.navidrome_password, song_id)
    start = wrap_audio.pick_start_offset(song.get("duration"))
    try:
        clip = wrap_audio.make_preview_clip(url, start)
    except Exception as exc:
        logger.exception("Échec d'extraction de l'aperçu audio pour la piste %s", song_id)
        raise HTTPException(502, f"Impossible de générer l'aperçu audio : {exc}")

    with open(cache_path, "wb") as f:
        f.write(clip)
    return Response(content=clip, media_type="audio/mpeg")


@router.delete("/{wrap_id}")
def delete_wrap(wrap_id: int, db: Session = Depends(get_db)):
    wrap = db.get(Wrap, wrap_id)
    if wrap is None:
        raise HTTPException(404, "Wrap introuvable")

    _cleanup_wrap_artifacts(get_settings(db), wrap)

    db.delete(wrap)
    db.commit()
    return {"ok": True}
