"""Calcule les statistiques d'un Wrap (bilan d'ecoute) sur une periode
calendaire exacte - voir models.Wrap. Les endpoints "stats" agreges de
Last.fm/ListenBrainz (user.getTopArtists period=, /1/stats/user/.../artists
range=) utilisent des fenetres glissantes, pas calees sur le calendrier, et
ne permettent donc pas de reconstituer "novembre 2025" avec precision -
d'ou le choix de parcourir le journal brut des ecoutes (getRecentTracks /
listens) et d'agreger nous-memes.

ListenBrainz en priorite, Last.fm en repli : la cle API Last.fm de ce projet
s'est retrouvee bloquee ("Pro Required", erreur 33, sur TOUTES ses methodes -
pas specifique a cette fonctionnalite) - voir lastfm.get_recent_tracks pour
le detail. ListenBrainz reste gratuit et verifie fonctionnel ; Last.fm
redevient utilisable des qu'une cle valide (ou un abonnement Pro) est en
place, sans autre changement de code."""

from collections import Counter
from datetime import date, datetime, timedelta, timezone

from ..models import Settings, WrapPeriodType
from . import lastfm, listenbrainz

# Duree moyenne retenue quand la source ne fournit pas la duree reelle de la
# piste (systematique avec Last.fm, occasionnel avec ListenBrainz selon ce
# que le scrobbler a soumis) - cf. duree moyenne d'une piste commercialisee.
FALLBACK_TRACK_MINUTES = 3.5
TOP_N = 10
PLAYLIST_SIZE = 30


def resolve_period(period_type: WrapPeriodType, reference: date | None = None) -> tuple[date, date]:
    """Renvoie (debut inclus, fin exclue). "Mois passe" = dernier mois
    calendaire COMPLET, jamais le mois en cours meme partiellement ecoule
    (ex. le 3 decembre, "mois passe" = novembre, pas decembre). "Annee
    passee" = l'annee EN COURS depuis le 1er janvier jusqu'a aujourd'hui
    inclus (comme Spotify Wrapped, publie en fin d'annee avec les ~11 mois
    deja ecoules - pas l'annee civile precedente)."""
    today = reference or date.today()
    if period_type == WrapPeriodType.month:
        first_of_this_month = today.replace(day=1)
        if first_of_this_month.month == 1:
            start = first_of_this_month.replace(year=first_of_this_month.year - 1, month=12)
        else:
            start = first_of_this_month.replace(month=first_of_this_month.month - 1)
        return start, first_of_this_month
    if period_type == WrapPeriodType.year:
        return date(today.year, 1, 1), today + timedelta(days=1)
    raise ValueError(f"Type de periode inconnu : {period_type}")


def _to_ts(d: date) -> int:
    return int(datetime.combine(d, datetime.min.time(), tzinfo=timezone.utc).timestamp())


def _normalize_listenbrainz(raw: list[dict]) -> list[dict]:
    plays = []
    for item in raw:
        meta = item.get("track_metadata") or {}
        artist, track = meta.get("artist_name"), meta.get("track_name")
        if not artist or not track:
            continue
        duration_ms = (meta.get("additional_info") or {}).get("duration_ms")
        plays.append({"artist": artist, "track": track, "album": meta.get("release_name"), "duration_ms": duration_ms})
    return plays


def _normalize_lastfm(raw: list[dict]) -> list[dict]:
    plays = []
    for item in raw:
        artist = (item.get("artist") or {}).get("#text")
        track = item.get("name")
        if not artist or not track:
            continue
        plays.append({"artist": artist, "track": track, "album": (item.get("album") or {}).get("#text"), "duration_ms": None})
    return plays


def collect_period_stats(
    settings: Settings, start: date, end: date, listenbrainz_username_override: str | None = None
) -> dict | None:
    """None si aucun service de scrobbling n'est configure ou si la periode
    n'a aucune ecoute enregistree - a distinguer d'un dict avec des compteurs
    a zero (periode valide mais vide), que le job appelant doit traiter
    comme un echec ("rien a montrer") plutot qu'un wrap vide.

    listenbrainz_username_override : pour un Wrap genere "pour" un
    utilisateur Navidrome precis (voir NavidromeUserMapping) - prioritaire
    sur settings.listenbrainz_username (reglage global, partage par toute
    l'installation)."""
    start_ts, end_ts = _to_ts(start), _to_ts(end)
    listenbrainz_username = listenbrainz_username_override or settings.listenbrainz_username

    if listenbrainz_username:
        plays = _normalize_listenbrainz(listenbrainz.get_listens(listenbrainz_username, start_ts, end_ts))
    elif settings.lastfm_username and settings.lastfm_api_key:
        # api_secret/session_key (connexion complete du compte dans les
        # Reglages, pas juste la cle API) permettent de signer la requete et
        # de contourner le reglage de confidentialite "Hide recent listening
        # information" - voir lastfm.get_recent_tracks pour le detail.
        plays = _normalize_lastfm(
            lastfm.get_recent_tracks(
                settings.lastfm_username, settings.lastfm_api_key, start_ts, end_ts,
                api_secret=settings.lastfm_api_secret, session_key=settings.lastfm_session_key,
            )
        )
    else:
        return None

    if not plays:
        return None

    artist_counts = Counter(p["artist"] for p in plays)
    track_counts = Counter((p["artist"], p["track"]) for p in plays)
    album_counts = Counter((p["artist"], p["album"]) for p in plays if p["album"])
    # Piste la plus jouee PAR album (pas juste par artiste) - permet de savoir
    # quelle piste precise utiliser comme musique de fond pour le slide "album
    # du moment" (voir routers/wrap.py:_enrich_media), plutot que de deviner
    # via une piste quelconque du meme artiste.
    track_album_counts = Counter((p["artist"], p["track"], p["album"]) for p in plays if p["album"])

    total_ms = sum(p["duration_ms"] for p in plays if p["duration_ms"])
    missing_duration_count = sum(1 for p in plays if not p["duration_ms"])
    total_ms += missing_duration_count * FALLBACK_TRACK_MINUTES * 60_000

    top_albums = []
    for (artist, album), count in album_counts.most_common(TOP_N):
        candidates = [
            (track, c) for (a, track, al), c in track_album_counts.items() if a == artist and al == album
        ]
        top_track = max(candidates, key=lambda x: x[1])[0] if candidates else None
        top_albums.append({"artist": artist, "album": album, "plays": count, "top_track": top_track})

    return {
        "total_plays": len(plays),
        "distinct_artists": len(artist_counts),
        "total_minutes": round(total_ms / 60_000),
        "top_artists": [{"name": name, "plays": count} for name, count in artist_counts.most_common(TOP_N)],
        "top_tracks": [
            {"artist": artist, "track": track, "plays": count}
            for (artist, track), count in track_counts.most_common(TOP_N)
        ],
        "top_albums": top_albums,
        "playlist_candidates": [
            {"artist": artist, "track": track} for (artist, track), _ in track_counts.most_common(PLAYLIST_SIZE)
        ],
    }
