from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from .models import DownloadStatus, LyricsStatus, OwnershipStatus, ReleaseType, TaggingStatus, WrapPeriodType, WrapStatus


class ArtistSearchResult(BaseModel):
    musicbrainz_id: str
    name: str
    disambiguation: str | None = None
    image_url: str | None = None
    already_followed: bool = False
    country: str | None = None
    area_name: str | None = None
    artist_type: str | None = None


class ArtistSearchPage(BaseModel):
    results: list[ArtistSearchResult]
    total: int
    offset: int
    limit: int


class RecommendedSource(BaseModel):
    # id absent pour une source ListenBrainz (artiste le plus ecoute d'apres
    # les scrobbles, pas necessairement suivi dans l'app - voir
    # scheduler.refresh_listenbrainz_recommendations) : toujours present pour
    # les sources Last.fm/MusicBrainz, qui sont par construction des artistes
    # suivis (donc de vraies lignes Artist).
    id: int | None = None
    name: str


class ReleaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    artist_id: int
    artist_name: str
    artist_image_url: str | None = None
    title: str
    release_type: ReleaseType
    release_date: date | None
    cover_url: str | None
    musicbrainz_id: str
    deezer_id: str | None
    lastfm_url: str | None
    spotify_id: str | None
    youtube_music_url: str | None
    ownership_status: OwnershipStatus
    download_status: DownloadStatus
    download_error: str | None
    notified_at: datetime | None


class ReleasePageOut(BaseModel):
    results: list[ReleaseOut]
    total: int
    offset: int
    limit: int


class ArtistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    image_url: str | None
    musicbrainz_id: str
    deezer_id: str | None
    lastfm_url: str | None
    spotify_id: str | None
    ytmusic_url: str | None
    country: str | None
    area_name: str | None
    bio: str | None
    album_count: int
    release_count: int
    latest_release_date: date | None
    is_followed: bool
    is_recommended: bool
    recommended_because: list[RecommendedSource] = []
    is_recommended_lb: bool = False
    recommended_because_lb: list[RecommendedSource] = []
    is_recommended_similar_users: bool = False
    recommended_because_similar_users: list[RecommendedSource] = []
    notify_enabled: bool
    auto_download: bool
    followed_release_types: list[str]

    # La colonne DB est nullable (None pour un artiste normal, non recommande) -
    # normalise en liste vide pour eviter un `null` cote frontend.
    @field_validator("recommended_because", "recommended_because_lb", "recommended_because_similar_users", mode="before")
    @classmethod
    def _default_recommended_because(cls, v):
        return v or []


class ArtistPageOut(BaseModel):
    results: list[ArtistOut]
    total: int
    offset: int
    limit: int


class ArtistWithReleases(ArtistOut):
    releases: list[ReleaseOut] = []


class FollowArtistIn(BaseModel):
    musicbrainz_id: str
    notify_enabled: bool = True
    auto_download: bool = False
    followed_release_types: list[str] = []


class ArtistUpdateIn(BaseModel):
    is_followed: bool | None = None
    notify_enabled: bool | None = None
    auto_download: bool | None = None
    followed_release_types: list[str] | None = None


class TopTrackOut(BaseModel):
    title: str
    playcount: int | None = None
    listeners: int | None = None
    album_title: str | None = None
    release_date: date | None = None
    cover_url: str | None = None
    video_id: str | None = None
    # Release deja en base correspondant a album_title (voir routers/artists.py:top_tracks) -
    # necessaire pour le bouton telecharger (POST /releases/{id}/tracks/{video_id}/download),
    # absent quand aucune correspondance fiable n'a ete trouvee.
    release_id: int | None = None
    featured_artists: list[str] = []


class TrackOut(BaseModel):
    title: str
    video_id: str
    duration: str | None = None
    owned: bool | None = None
    featured_artists: list[str] = []


class SimilarArtistOut(BaseModel):
    name: str
    image_url: str | None = None
    musicbrainz_id: str
    country: str | None = None
    area_name: str | None = None


class SimilarUserListenOut(BaseModel):
    title: str
    artist: str
    album: str | None = None
    cover_url: str | None = None
    listened_by: str
    listened_at: int | None = None


class TrackChoice(BaseModel):
    title: str
    position: int
    disc_number: int
    recording_id: str | None = None
    release_mbid: str | None = None
    artist_credit: str | None = None


class TaggingItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    release_id: int | None
    artist_name: str | None
    release_title: str | None
    release_cover_url: str | None = None
    release_date: date | None = None
    source_folder: str
    source_path: str
    # Chemin complet relatif au dossier de telechargements (ex:
    # "The Prodigy/Album/01 - piste.mp3"), pour reconstruire l'arborescence
    # reelle cote frontend - contrairement a source_folder qui ne retient que
    # le 1er niveau. Calcule a la volee (voir routers/tagging.py:_to_out), pas
    # stocke : ne depend que de source_path + du reglage courant.
    relative_path: str
    original_filename: str
    status: TaggingStatus
    suggested_track_title: str | None
    suggested_track_number: int | None
    suggested_disc_number: int | None
    match_score: float | None
    target_path: str | None
    error_message: str | None
    created_at: datetime


class TaggingConfirmIn(BaseModel):
    track_title: str
    track_number: int | None = None
    disc_number: int | None = None
    recording_id: str | None = None
    release_mbid: str | None = None
    track_artist_credit: str | None = None


class ReleaseGroupChoice(BaseModel):
    musicbrainz_id: str
    title: str
    release_type: ReleaseType
    release_date: date | None = None


class ReleaseCreateIn(BaseModel):
    """Ajout manuel d'une carte album vide (recherche au-dessus de la colonne
    de droite du Backlog) - plus de source_folder : on peut l'ajouter sans
    qu'aucun fichier n'y soit encore rattache, puis y glisser des fichiers."""

    artist_musicbrainz_id: str
    artist_name: str
    release_group_musicbrainz_id: str
    release_title: str
    release_type: ReleaseType
    release_date: date | None = None


class ReleaseCardOut(BaseModel):
    release_id: int
    artist_name: str
    release_title: str
    cover_url: str | None = None
    release_date: date | None = None
    release_type: ReleaseType


class TaggingSearchIn(BaseModel):
    item_ids: list[int]
    scope: Literal["followed", "musicbrainz"]


class AssignItemsIn(BaseModel):
    item_ids: list[int]


class SettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    metube_url: str | None
    metube_public_url: str | None
    navidrome_url: str | None
    navidrome_username: str | None
    navidrome_password: str | None
    lastfm_api_key: str | None
    lastfm_api_secret: str | None
    lastfm_session_key: str | None
    lastfm_username: str | None
    smtp_host: str | None
    smtp_port: int | None
    smtp_user: str | None
    smtp_password: str | None
    smtp_from: str | None
    smtp_to: str | None
    notify_email_enabled: bool
    pushbullet_token: str | None
    notify_pushbullet_enabled: bool
    scan_cron: str
    lastfm_recommendations_cron: str
    listenbrainz_username: str | None
    listenbrainz_recommendations_cron: str
    calendar_token: str | None
    tagging_downloads_path: str
    tagging_library_path: str


class SettingsUpdateIn(BaseModel):
    metube_url: str | None = None
    metube_public_url: str | None = None
    navidrome_url: str | None = None
    navidrome_username: str | None = None
    navidrome_password: str | None = None
    lastfm_api_key: str | None = None
    lastfm_api_secret: str | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_to: str | None = None
    notify_email_enabled: bool | None = None
    pushbullet_token: str | None = None
    notify_pushbullet_enabled: bool | None = None
    scan_cron: str | None = None
    lastfm_recommendations_cron: str | None = None
    listenbrainz_username: str | None = None
    listenbrainz_recommendations_cron: str | None = None
    tagging_downloads_path: str | None = None
    tagging_library_path: str | None = None


class GenreStatOut(BaseModel):
    name: str
    song_count: int
    percent: float


class NavidromeStatsOut(BaseModel):
    artist_count: int
    album_count: int
    song_count: int
    scanning: bool
    last_scan_count: int | None = None
    top_genres: list[GenreStatOut] = []
    # URL de base Navidrome (pas de secret : le mot de passe/token Subsonic
    # n'est jamais renvoye) - utilisee cote frontend pour construire des liens
    # directs vers un album/artiste dans l'interface web native de Navidrome,
    # voir NavidromePage.tsx.
    web_url: str | None = None


class NowPlayingEntryOut(BaseModel):
    username: str | None = None
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    minutes_ago: int | None = None
    player_name: str | None = None
    cover_art_id: str | None = None


class RecentlyPlayedAlbumOut(BaseModel):
    id: str
    name: str
    artist: str | None = None
    play_count: int | None = None
    played: datetime | None = None


class RecentlyAddedAlbumOut(BaseModel):
    id: str
    name: str
    artist: str | None = None
    cover_art_id: str | None = None
    created: datetime | None = None


class StarredAlbumOut(BaseModel):
    id: str
    name: str
    artist: str | None = None
    cover_art_id: str | None = None


class NavidromeStarredOut(BaseModel):
    artist_names: list[str] = []
    albums: list[StarredAlbumOut] = []
    song_count: int = 0


class AlbumDecadeOut(BaseModel):
    decade: str
    count: int


class NavidromeScanIn(BaseModel):
    full: bool = False


class TestConnectionResult(BaseModel):
    ok: bool
    message: str


class LastfmAuthStartOut(BaseModel):
    token: str
    auth_url: str


class LastfmScrobbleStatsOut(BaseModel):
    username: str
    playcount: int
    url: str | None = None


class ListenbrainzScrobbleStatsOut(BaseModel):
    username: str
    listen_count: int


class ScrobblingStatsOut(BaseModel):
    # Chaque service est independant l'un de l'autre - absent (None) s'il
    # n'est pas configure/connecte, plutot que de faire echouer toute la
    # reponse (voir routers/scrobbling.py, meme degrade silencieux que les
    # autres widgets du tableau de bord).
    lastfm: LastfmScrobbleStatsOut | None = None
    listenbrainz: ListenbrainzScrobbleStatsOut | None = None


class RedditPostOut(BaseModel):
    title: str
    url: str | None = None
    author: str
    published_at: str | None = None
    preview: str


class GithubReleaseOut(BaseModel):
    version: str
    url: str | None = None
    published_at: str | None = None
    preview: str


class LastfmAuthFinishIn(BaseModel):
    token: str


class LyricsStatsOut(BaseModel):
    total: int
    missing: int
    plain: int
    synced: int
    # Pistes "missing"/"plain" que la prochaine mise a jour interrogera (hors
    # titres deja cherches sans succes recemment, voir services/lyrics.py).
    update_candidates: int
    not_found_recently: int
    errors: int
    last_scan_at: datetime | None


class LyricsErrorGroupOut(BaseModel):
    category: str
    count: int
    example_path: str
    example_detail: str | None


class LyricsJobOut(BaseModel):
    kind: Literal["scan", "update"] | None
    running: bool
    processed: int
    total: int
    updated: int
    not_found: int
    errors: int
    started_at: datetime | None
    finished_at: datetime | None
    message: str | None


class LyricsJobIn(BaseModel):
    force: bool = False


class LyricsTrackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    path: str
    artist: str | None
    title: str | None
    album: str | None
    status: LyricsStatus
    source: str | None
    lookup_at: datetime | None
    lookup_result: str | None
    lookup_error: str | None
    lookup_error_detail: str | None


class LyricsTrackPage(BaseModel):
    items: list[LyricsTrackOut]
    total: int


class WrapCreateIn(BaseModel):
    period_type: WrapPeriodType
    navidrome_username: str | None = None


class WrapOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    period_type: WrapPeriodType
    period_start: date
    period_end: date
    status: WrapStatus
    error_message: str | None
    navidrome_playlist_id: str | None
    navidrome_username: str | None
    stats_json: dict | None
    created_at: datetime


class NavidromeUserMappingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    navidrome_username: str
    listenbrainz_username: str | None


class NavidromeUserMappingUpdateIn(BaseModel):
    listenbrainz_username: str | None = None
