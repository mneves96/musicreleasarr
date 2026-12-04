import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session, selectinload

from ..db import SessionLocal, get_db
from ..enrichment import get_or_create_artist, resolve_artist_by_name, resolve_mbid_by_name
from ..matching import best_match, normalize_text
from ..models import ALL_RELEASE_TYPES, Artist, NavidromeUserMapping, Release, ReleaseType
from ..schemas import (
    ArtistOut,
    ArtistPageOut,
    ArtistUpdateIn,
    ArtistWithReleases,
    FollowArtistIn,
    SimilarArtistOut,
    SimilarUserListenOut,
    TestConnectionResult,
    TopTrackOut,
)
from ..services import deezer, lastfm, listenbrainz, musicbrainz, navidrome, ytmusic
from .. import scheduler

logger = logging.getLogger("dedieufy.artists")

router = APIRouter(prefix="/api/artists", tags=["artists"])

TOP_TRACKS_LIMIT = 5
TOP_TRACKS_MAX_LIMIT = 50
SIMILAR_ARTISTS_LIMIT = 5
SIMILAR_ARTISTS_MAX_MBID_RESOLUTIONS = 5
ARTISTS_DEFAULT_LIMIT = 30
ARTISTS_MAX_LIMIT = 100


def _album_count_subquery():
    return (
        select(func.count(Release.id))
        .where(Release.artist_id == Artist.id, Release.release_type == ReleaseType.album)
        .correlate(Artist)
        .scalar_subquery()
    )


def _latest_release_date_subquery():
    return (
        select(func.max(Release.release_date))
        .where(Release.artist_id == Artist.id)
        .correlate(Artist)
        .scalar_subquery()
    )


def _paginated_artists(
    db: Session, base_filter: ColumnElement, offset: int, limit: int, q: str | None, sort: str
) -> tuple[list[Artist], int]:
    """Pagination + tri partages entre la liste des suivis et celle des
    recommandations Last.fm - le tri "albums"/"latest" est calcule en SQL
    (sous-requetes correlees) pour rester correct a travers les pages, pas
    juste au sein de la page courante. selectinload() charge les releases de
    la page en 1 requete groupee (IN ...) au lieu d'un aller-retour par
    artiste : sans ca, chaque acces a ArtistOut.album_count/release_count/
    latest_release_date (proprietes Python lisant artist.releases) declenchait
    une requete individuelle - un N+1 qui dominait largement le temps de
    reponse sur une liste de plusieurs dizaines d'artistes."""
    query = db.query(Artist).filter(base_filter)
    if q:
        query = query.filter(Artist.name.ilike(f"%{q}%"))

    total = query.count()

    if sort == "albums":
        query = query.order_by(_album_count_subquery().desc(), Artist.name)
    elif sort == "latest":
        query = query.order_by(_latest_release_date_subquery().desc().nullslast(), Artist.name)
    else:
        query = query.order_by(Artist.name)

    artists = query.options(selectinload(Artist.releases)).offset(offset).limit(limit).all()
    return artists, total


def _safe_track_info(artist_name: str, track_name: str, api_key: str) -> dict | None:
    try:
        return lastfm.get_track_info(artist_name, track_name, api_key)
    except Exception:
        return None


def _safe_song_match(artist_name: str, track_name: str) -> dict | None:
    try:
        return ytmusic.search_song_match(artist_name, track_name)
    except Exception:
        return None


def _as_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@router.get("", response_model=ArtistPageOut)
def list_followed(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=ARTISTS_DEFAULT_LIMIT, ge=1, le=ARTISTS_MAX_LIMIT),
    q: str | None = Query(default=None),
    sort: str = Query(default="name", pattern="^(name|albums|latest)$"),
    db: Session = Depends(get_db),
):
    artists, total = _paginated_artists(db, Artist.is_followed.is_(True), offset, limit, q, sort)
    return ArtistPageOut(results=artists, total=total, offset=offset, limit=limit)


def _get_or_create_artist(db: Session, musicbrainz_id: str) -> Artist:
    try:
        settings = scheduler.get_settings(db)
        return get_or_create_artist(db, musicbrainz_id, settings.lastfm_api_key)
    except Exception as exc:
        # MusicBrainz est rate-limite/parfois lent : mieux vaut un 502 clair et
        # invitant a reessayer qu'un 500 brut qui laisse croire a un bug.
        raise HTTPException(502, f"MusicBrainz indisponible, réessaie dans un instant : {exc}") from exc


def _scan_in_background(artist_id: int) -> None:
    """Le scan (decouverte MusicBrainz + YouTube Music) domine largement le temps
    de reponse de "suivre"/"previsualiser" un artiste (pagination MusicBrainz
    limitee a 1 req/s). On le deporte donc en tache de fond, avec sa propre
    session DB puisque celle de la requete HTTP sera deja fermee. Un echec ici
    (reseau flaky) sera retente par le cron ou le bouton "Actualiser"."""
    with SessionLocal() as db:
        artist = db.get(Artist, artist_id)
        if artist is None:
            return
        try:
            scheduler.scan_artist(db, artist)
        except Exception:
            logger.exception("Scan echoue pour %s, sera retente automatiquement", artist.name)


class PreviewIn(BaseModel):
    musicbrainz_id: str


@router.post("/preview", response_model=ArtistOut)
def preview_artist(payload: PreviewIn, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Cree/recupere la fiche d'un artiste et lance un scan en arriere-plan, sans
    le faire suivre - permet d'ouvrir la page d'un artiste trouve par la
    recherche pour consulter sa discographie avant de decider de le suivre."""
    artist = _get_or_create_artist(db, payload.musicbrainz_id)
    background_tasks.add_task(_scan_in_background, artist.id)
    return artist


@router.post("", response_model=ArtistOut)
def follow_artist(payload: FollowArtistIn, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    artist = _get_or_create_artist(db, payload.musicbrainz_id)

    artist.is_followed = True
    # Suivre une recommandation la fait sortir de la liste des recommandations
    # (voir GET /recommended, filtre sur is_followed=False) - on nettoie aussi
    # le flag lui-meme pour ne pas laisser une fiche "suivie" ET "recommandee"
    # en meme temps (invariant documente sur Artist.is_recommended, valable
    # pour les deux sources - Last.fm et ListenBrainz).
    artist.is_recommended = False
    artist.recommended_because = None
    artist.is_recommended_lb = False
    artist.recommended_because_lb = None
    artist.notify_enabled = payload.notify_enabled
    artist.auto_download = payload.auto_download
    artist.followed_release_types = [
        t for t in payload.followed_release_types if t in ALL_RELEASE_TYPES
    ]
    db.commit()
    db.refresh(artist)

    background_tasks.add_task(_scan_in_background, artist.id)
    return artist


@router.post("/import-favorites", response_model=TestConnectionResult)
def import_favorites(background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    settings = scheduler.get_settings(db)
    if not (settings.navidrome_url and settings.navidrome_username and settings.navidrome_password):
        raise HTTPException(422, "Connexion Navidrome non configurée dans les réglages")

    try:
        names = navidrome.get_starred_artists(
            settings.navidrome_url, settings.navidrome_username, settings.navidrome_password
        )
    except Exception as exc:
        raise HTTPException(502, f"Impossible de récupérer les favoris Navidrome : {exc}") from exc

    if not names:
        return TestConnectionResult(ok=True, message="Aucun artiste favori trouvé dans Navidrome")

    background_tasks.add_task(scheduler.import_navidrome_favorite_artists, names)
    return TestConnectionResult(
        ok=True,
        message=f"Import lancé pour {len(names)} artiste(s) favori(s) - ça peut prendre plusieurs minutes",
    )


@router.get("/recommended", response_model=ArtistPageOut)
def recommended_artists(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=ARTISTS_DEFAULT_LIMIT, ge=1, le=ARTISTS_MAX_LIMIT),
    q: str | None = Query(default=None),
    sort: str = Query(default="name", pattern="^(name|albums|latest)$"),
    db: Session = Depends(get_db),
):
    """Recommandations personnalisees Last.fm, stockees comme de vraies lignes
    Artist (is_recommended=True) - meme table que les artistes suivis, meme
    schema de sortie, rafraichies chaque nuit par le scheduler (voir
    scheduler.refresh_lastfm_recommendations) ou a la demande via
    POST /recommended/refresh. Simple lecture DB : aucun appel reseau ici.

    IMPORTANT : cette route doit rester declaree AVANT /{artist_id} ci-dessous,
    sinon Starlette la fait matcher comme artist_id="recommended" (404/422)."""
    artists, total = _paginated_artists(
        db, (Artist.is_recommended.is_(True)) & (Artist.is_followed.is_(False)), offset, limit, q, sort
    )
    return ArtistPageOut(results=artists, total=total, offset=offset, limit=limit)


@router.post("/recommended/refresh", response_model=TestConnectionResult)
def refresh_recommended_artists(background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Rafraichissement manuel (bouton "Rafraichir" de l'onglet Recommandations),
    meme logique que le job nocturne - deportee en tache de fond car elle
    peut prendre plusieurs secondes/minutes (appels Last.fm + resolutions
    MusicBrainz limitees a 1 req/s)."""
    settings = scheduler.get_settings(db)
    if not (settings.lastfm_api_key and settings.lastfm_api_secret and settings.lastfm_session_key):
        raise HTTPException(422, "Connecte Last.fm dans Réglages pour rafraîchir les recommandations")
    background_tasks.add_task(scheduler.run_refresh_lastfm_recommendations)
    return TestConnectionResult(ok=True, message="Rafraîchissement des recommandations lancé")


@router.get("/recommended-listenbrainz", response_model=ArtistPageOut)
def recommended_artists_listenbrainz(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=ARTISTS_DEFAULT_LIMIT, ge=1, le=ARTISTS_MAX_LIMIT),
    q: str | None = Query(default=None),
    sort: str = Query(default="name", pattern="^(name|albums|latest)$"),
    db: Session = Depends(get_db),
):
    """Pendant ListenBrainz de GET /recommended ci-dessus (voir
    Artist.is_recommended_lb) : exactement le meme principe (memes lignes
    Artist, meme pagination/tri, meme rafraichissement nocturne + bouton
    manuel), mais source ET graine differentes - l'ecoute reelle de
    l'utilisateur (scrobbles, Navidrome -> ListenBrainz) plutot que les
    artistes suivis dans l'app. Simple lecture DB : aucun appel reseau ici.

    IMPORTANT : cette route doit rester declaree AVANT /{artist_id} plus bas,
    meme raison que /recommended."""
    artists, total = _paginated_artists(
        db, (Artist.is_recommended_lb.is_(True)) & (Artist.is_followed.is_(False)), offset, limit, q, sort
    )
    return ArtistPageOut(results=artists, total=total, offset=offset, limit=limit)


class RefreshForUserIn(BaseModel):
    # Rafraichit "pour" un utilisateur Navidrome precis (voir
    # NavidromeUserMapping) plutot que le reglage ListenBrainz global -
    # absent/None : comportement inchange (reglage global).
    navidrome_username: str | None = None


def _resolve_listenbrainz_username(db: Session, navidrome_username: str | None) -> str | None:
    if not navidrome_username:
        return None
    mapping = db.query(NavidromeUserMapping).filter(NavidromeUserMapping.navidrome_username == navidrome_username).first()
    if mapping is None or not mapping.listenbrainz_username:
        raise HTTPException(
            422, f"Aucun compte ListenBrainz associé à {navidrome_username} - à faire dans Réglages"
        )
    return mapping.listenbrainz_username


@router.post("/recommended-listenbrainz/refresh", response_model=TestConnectionResult)
def refresh_recommended_artists_listenbrainz(
    background_tasks: BackgroundTasks, payload: RefreshForUserIn = RefreshForUserIn(), db: Session = Depends(get_db)
):
    """Rafraichissement manuel (bouton "Rafraichir" de l'onglet Recommandations
    ListenBrainz), meme logique que le job nocturne - deportee en tache de
    fond car elle peut prendre quelques secondes (stats + similarite,
    aucune throttle cote ListenBrainz contrairement a MusicBrainz)."""
    listenbrainz_username = _resolve_listenbrainz_username(db, payload.navidrome_username)
    settings = scheduler.get_settings(db)
    if not listenbrainz_username and not settings.listenbrainz_username:
        raise HTTPException(422, "Renseigne ton nom d'utilisateur ListenBrainz dans Réglages")
    background_tasks.add_task(scheduler.run_refresh_listenbrainz_recommendations, listenbrainz_username)
    return TestConnectionResult(ok=True, message="Rafraîchissement des recommandations lancé")


@router.get("/recommended-similar-users", response_model=ArtistPageOut)
def recommended_artists_similar_users(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=ARTISTS_DEFAULT_LIMIT, ge=1, le=ARTISTS_MAX_LIMIT),
    q: str | None = Query(default=None),
    sort: str = Query(default="name", pattern="^(name|albums|latest)$"),
    db: Session = Depends(get_db),
):
    """3e source de recommandation (voir Artist.is_recommended_similar_users) :
    meme principe que GET /recommended-listenbrainz ci-dessus, mais la graine
    est l'ecoute d'AUTRES UTILISATEURS ListenBrainz au gout proche du notre,
    pas la notre - voir scheduler.refresh_similar_users_recommendations.
    Simple lecture DB : aucun appel reseau ici.

    IMPORTANT : cette route doit rester declaree AVANT /{artist_id} plus bas,
    meme raison que /recommended."""
    artists, total = _paginated_artists(
        db, (Artist.is_recommended_similar_users.is_(True)) & (Artist.is_followed.is_(False)), offset, limit, q, sort
    )
    return ArtistPageOut(results=artists, total=total, offset=offset, limit=limit)


@router.post("/recommended-similar-users/refresh", response_model=TestConnectionResult)
def refresh_recommended_artists_similar_users(background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Rafraichissement manuel (bouton "Rafraichir" de l'onglet Recommandations
    "utilisateurs similaires"), meme logique que le job nocturne."""
    settings = scheduler.get_settings(db)
    if not settings.listenbrainz_username:
        raise HTTPException(422, "Renseigne ton nom d'utilisateur ListenBrainz dans Réglages")
    background_tasks.add_task(scheduler.run_refresh_similar_users_recommendations)
    return TestConnectionResult(ok=True, message="Rafraîchissement des recommandations lancé")


@router.get("/similar-users-feed", response_model=list[SimilarUserListenOut])
def similar_users_feed(db: Session = Depends(get_db)):
    """Equivalent fait-maison du "Network Feed" de listenbrainz.org (page
    "What are similar users listening to?") : liste brute des dernieres
    ecoutes des utilisateurs au gout proche du notre, PAS agregee par artiste
    (voir GET /recommended-similar-users pour la version agregee) - voir
    listenbrainz.get_similar_users_feed. Reste volontairement leger (pas de
    resolution MusicBrainz/YouTube ici) : "lire" et "aller a l'artiste" sont
    des actions a la demande, voir resolve_track_play/resolve_artist_preview
    ci-dessous."""
    settings = scheduler.get_settings(db)
    if not settings.listenbrainz_username:
        raise HTTPException(422, "Renseigne ton nom d'utilisateur ListenBrainz dans Réglages")
    return listenbrainz.get_similar_users_feed(settings.listenbrainz_username)


class ResolveTrackPlayIn(BaseModel):
    artist: str
    title: str


@router.post("/resolve-track-play")
def resolve_track_play(payload: ResolveTrackPlayIn):
    """Resout une piste du feed "utilisateurs similaires" en video YouTube
    Music jouable, A LA DEMANDE (au clic sur "lire" d'une seule ligne) -
    jamais eagerement pour tout le feed, qui pourrait compter des dizaines de
    pistes/artistes differents. Reutilise _safe_song_match (deja utilise par
    top_tracks ci-dessus)."""
    match = _safe_song_match(payload.artist, payload.title)
    return {"video_id": match.get("video_id") if match else None}


class ResolveArtistPreviewIn(BaseModel):
    artist_name: str


@router.post("/resolve-artist-preview", response_model=ArtistOut)
def resolve_artist_preview(payload: ResolveArtistPreviewIn, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Equivalent de POST /preview mais a partir d'un simple NOM d'artiste
    (pas d'un mbid deja connu) - utilise par le feed "utilisateurs similaires"
    au clic sur une piste pour aller a sa fiche artiste, meme si cet artiste
    n'a jamais ete vu dans l'app. A LA DEMANDE uniquement (une resolution
    MusicBrainz par clic, jamais eagerement pour tout le feed)."""
    mbid = resolve_mbid_by_name(payload.artist_name, threshold=scheduler.FAVORITE_MATCH_THRESHOLD)
    if mbid is None:
        raise HTTPException(404, "Artiste introuvable sur MusicBrainz")
    artist = _get_or_create_artist(db, mbid)
    background_tasks.add_task(_scan_in_background, artist.id)
    return artist


def _enrich_track_album(releases: list[Release], lastfm_album: dict) -> tuple[str | None, str | None, date | None, int | None]:
    """Resout (album_title, cover_url, release_date, release_id) pour un
    titre a partir du detail Last.fm du morceau (voir _safe_track_info) -
    prefere une release deja en base quand son titre correspond (meilleure
    resolution, deja recuperee via Deezer/Cover Art Archive) que celle de
    `releases` (peut etre vide, ex: artiste pas encore en base cote
    routers/stats.py:favorites), sinon retombe sur ce que Last.fm associe au
    morceau. Reutilise par top_tracks() ci-dessous et les favoris d'ecoute."""
    lf_title = lastfm_album.get("title")
    if not lf_title:
        return None, None, None, None

    release_titles = [r.title for r in releases]
    if release_titles:
        idx = best_match(lf_title, release_titles, threshold=0.6)
        if idx is not None:
            matched = releases[idx]
            return matched.title, matched.cover_url, matched.release_date, matched.id

    images = lastfm_album.get("image") or []
    cover_url = next((img.get("#text") for img in reversed(images) if img.get("#text")), None)
    return lf_title, cover_url, None, None


@router.get("/{artist_id}/top-tracks", response_model=list[TopTrackOut])
def top_tracks(artist_id: int, limit: int = Query(default=TOP_TRACKS_LIMIT, ge=1, le=TOP_TRACKS_MAX_LIMIT), db: Session = Depends(get_db)):
    """Les titres les plus ecoutes de l'artiste (playcount Last.fm), avec
    lecture directe via le lecteur audio existant - meme principe que
    l'ecoute d'une release (ReleaseRow.tsx), video_id resolu via YouTube
    Music. La cover/date/nom d'album privilegient la release deja en base
    quand son titre correspond (meilleure resolution, deja recuperee via
    Deezer/Cover Art Archive) ; sinon on retombe sur ce que Last.fm associe
    au morceau. `limit` permet au frontend de charger 5 titres de plus a la
    demande ("Afficher plus") en refaisant simplement une requete plus large
    plutot qu'une vraie pagination par offset - Last.fm n'exposant qu'un
    classement global, redemander le top N+5 est aussi simple et fiable."""
    artist = db.get(Artist, artist_id)
    if artist is None:
        raise HTTPException(404, "Artiste introuvable")

    settings = scheduler.get_settings(db)
    if not settings.lastfm_api_key:
        raise HTTPException(422, "Clé API Last.fm requise dans Réglages pour les titres populaires")

    try:
        raw_tracks = lastfm.get_top_tracks(artist.name, settings.lastfm_api_key, limit=limit)
    except Exception as exc:
        raise HTTPException(502, f"Last.fm indisponible : {exc}") from exc

    if not raw_tracks:
        return []

    # Les resolutions Last.fm (detail du morceau) et YouTube Music (videoId +
    # artistes credites sur CE morceau, pour detecter un featuring) sont
    # independantes entre elles et entre morceaux - parallelisees pour ne pas
    # payer sequentiellement 2 x limit appels reseau.
    with ThreadPoolExecutor(max_workers=10) as pool:
        infos = list(pool.map(lambda t: _safe_track_info(artist.name, t.get("name", ""), settings.lastfm_api_key), raw_tracks))
        matches = list(pool.map(lambda t: _safe_song_match(artist.name, t.get("name", "")), raw_tracks))

    releases = artist.releases
    artist_name_normalized = normalize_text(artist.name)

    results: list[TopTrackOut] = []
    for track, info, match in zip(raw_tracks, infos, matches):
        name = track.get("name")
        if not name:
            continue

        lastfm_album = (info or {}).get("album") or {}
        album_title, cover_url, release_date, release_id = _enrich_track_album(releases, lastfm_album)

        credited = (match or {}).get("artists") or []
        featured_artists = [a for a in credited if normalize_text(a) != artist_name_normalized]

        results.append(
            TopTrackOut(
                title=name,
                playcount=_as_int(track.get("playcount")),
                listeners=_as_int(track.get("listeners")),
                album_title=album_title,
                release_date=release_date,
                cover_url=cover_url,
                video_id=(match or {}).get("video_id"),
                release_id=release_id,
                featured_artists=featured_artists,
            )
        )
    return results


@router.get("/{artist_id}/similar", response_model=list[SimilarArtistOut])
def similar_artists(artist_id: int, db: Session = Depends(get_db)):
    """Jusqu'a SIMILAR_ARTISTS_LIMIT artistes similaires (Last.fm
    artist.getSimilar), affiches uniquement sur la fiche d'un artiste suivi
    (voir ArtistPage.tsx). Cliquer dessus ouvre la meme fiche "apercu" qu'un
    resultat de recherche ou une recommandation Last.fm (POST
    /api/artists/preview cote frontend, meme flux que SearchPage.tsx) - ces
    artistes ne sont ni suivis ni stockes comme recommandation ici, juste
    resolus en mbid pour permettre l'ouverture de leur fiche.

    Last.fm ne sert quasiment plus jamais d'image d'artiste via son API
    (champ "image" present mais vide depuis son changement de politique
    autour de 2019) - on privilegie donc l'image deja en base si cet artiste
    y est deja connu (mbid resolu correspondant a un Artist existant), sinon
    on retombe sur Deezer (meme source que le suivi normal d'un artiste, voir
    enrichment.enrich_artist), Last.fm restant un dernier recours.
    Nationalite (pays/region) resolue de la meme maniere, en reutilisant le
    resultat de recherche MusicBrainz deja fait pour le mbid quand possible
    plutot que de repayer un appel separe - le nombre total d'appels
    MusicBrainz (throttle 1 req/s) reste borne a
    SIMILAR_ARTISTS_MAX_MBID_RESOLUTIONS sur tout l'endpoint."""
    artist = db.get(Artist, artist_id)
    if artist is None:
        raise HTTPException(404, "Artiste introuvable")

    settings = scheduler.get_settings(db)
    if not settings.lastfm_api_key:
        raise HTTPException(422, "Clé API Last.fm requise dans Réglages pour les artistes similaires")

    try:
        candidates = lastfm.get_similar_artists(artist.name, settings.lastfm_api_key, limit=15)
    except Exception as exc:
        raise HTTPException(502, f"Last.fm indisponible : {exc}") from exc

    results: list[SimilarArtistOut] = []
    mb_calls_used = 0
    for candidate in candidates:
        if len(results) >= SIMILAR_ARTISTS_LIMIT:
            break
        name = candidate.get("name")
        if not name:
            continue

        mbid = candidate.get("mbid") or None
        mb_match: dict | None = None
        if not mbid:
            if mb_calls_used >= SIMILAR_ARTISTS_MAX_MBID_RESOLUTIONS:
                continue
            mb_calls_used += 1
            mb_match = resolve_artist_by_name(name, threshold=scheduler.FAVORITE_MATCH_THRESHOLD)
            if mb_match is None:
                continue
            mbid = mb_match["id"]

        existing = db.query(Artist).filter(Artist.musicbrainz_id == mbid).first()
        if existing is not None:
            image_url = existing.image_url
            country, area_name = existing.country, existing.area_name
        else:
            image_url = lastfm.best_image({"image": candidate.get("image")}) if candidate.get("image") else None
            if not image_url:
                try:
                    deezer_match = deezer.search_artist(name)
                    if deezer_match:
                        image_url = deezer_match.get("picture_xl")
                except Exception:
                    logger.warning("Enrichissement Deezer indisponible pour l'artiste similaire %s", name)

            if mb_match is not None:
                country, area_name = musicbrainz.extract_area(mb_match)
            elif mb_calls_used < SIMILAR_ARTISTS_MAX_MBID_RESOLUTIONS:
                mb_calls_used += 1
                try:
                    country, area_name = musicbrainz.extract_area(musicbrainz.get_artist(mbid))
                except Exception:
                    country, area_name = None, None
            else:
                country, area_name = None, None

        results.append(
            SimilarArtistOut(name=name, image_url=image_url, musicbrainz_id=mbid, country=country, area_name=area_name)
        )
    return results


@router.post("/{artist_id}/scan", response_model=TestConnectionResult)
def scan_artist_now(artist_id: int, db: Session = Depends(get_db)):
    artist = db.get(Artist, artist_id)
    if artist is None:
        raise HTTPException(404, "Artiste introuvable")

    try:
        scheduler.scan_artist(db, artist)
    except Exception as exc:
        raise HTTPException(502, f"Échec du scan : {exc}") from exc

    return TestConnectionResult(ok=True, message="Scan terminé")


@router.get("/{artist_id}", response_model=ArtistWithReleases)
def get_artist(artist_id: int, db: Session = Depends(get_db)):
    artist = db.get(Artist, artist_id)
    if artist is None:
        raise HTTPException(404, "Artiste introuvable")
    return artist


@router.patch("/{artist_id}", response_model=ArtistOut)
def update_artist(artist_id: int, payload: ArtistUpdateIn, db: Session = Depends(get_db)):
    artist = db.get(Artist, artist_id)
    if artist is None:
        raise HTTPException(404, "Artiste introuvable")

    data = payload.model_dump(exclude_unset=True)
    if "followed_release_types" in data:
        data["followed_release_types"] = [
            t for t in data["followed_release_types"] if t in ALL_RELEASE_TYPES
        ]
    for key, value in data.items():
        setattr(artist, key, value)

    if data.get("is_followed") is True:
        # Meme invariant que follow_artist() : une fiche suivie ne doit pas
        # rester marquee comme recommandation (ex: coche "Suivre cet artiste"
        # depuis la fiche d'un artiste recommande, voir ArtistPage.tsx).
        artist.is_recommended = False
        artist.recommended_because = None
        artist.is_recommended_lb = False
        artist.recommended_because_lb = None

    db.commit()
    db.refresh(artist)
    return artist
