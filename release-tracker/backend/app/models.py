import enum
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class ReleaseType(str, enum.Enum):
    album = "album"
    ep = "ep"
    single = "single"
    compilation = "compilation"
    other = "other"


class DatePrecision(str, enum.Enum):
    day = "day"
    month = "month"
    year = "year"


class OwnershipStatus(str, enum.Enum):
    unknown = "unknown"
    owned = "owned"
    missing = "missing"


class DownloadStatus(str, enum.Enum):
    not_requested = "not_requested"
    queued = "queued"
    downloaded = "downloaded"
    failed = "failed"


class TaggingStatus(str, enum.Enum):
    needs_review = "needs_review"
    done = "done"
    error = "error"


ALL_RELEASE_TYPES = [t.value for t in ReleaseType]


class Artist(Base):
    __tablename__ = "artists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String, index=True)
    image_url: Mapped[str | None] = mapped_column(String, nullable=True)

    musicbrainz_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    deezer_id: Mapped[str | None] = mapped_column(String, nullable=True)
    lastfm_url: Mapped[str | None] = mapped_column(String, nullable=True)
    spotify_id: Mapped[str | None] = mapped_column(String, nullable=True)
    ytmusic_browse_id: Mapped[str | None] = mapped_column(String, nullable=True)

    country: Mapped[str | None] = mapped_column(String, nullable=True)
    area_name: Mapped[str | None] = mapped_column(String, nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)

    is_followed: Mapped[bool] = mapped_column(Boolean, default=False)
    # Recommande par Last.fm et importe automatiquement par le job nocturne
    # (voir scheduler.refresh_lastfm_recommendations) - stocke comme un Artist
    # normal (meme table que les suivis) pour reutiliser telle quelle l'UI de
    # la liste des artistes suivis. Jamais True en meme temps qu'is_followed :
    # suivre une recommandation la fait sortir du lot supprime/recree chaque nuit.
    is_recommended: Mapped[bool] = mapped_column(Boolean, default=False)
    # Artistes suivis dont la similarite (Last.fm artist.getSimilar) a fait
    # remonter cette recommandation, ex: [{"id": 12, "name": "Radiohead"}] -
    # affiche cote frontend ("Base sur : ..."), voir
    # scheduler.refresh_lastfm_recommendations. None/vide pour un artiste
    # normal (non recommande).
    recommended_because: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    # Pendant ListenBrainz de is_recommended/recommended_because ci-dessus (voir
    # scheduler.refresh_listenbrainz_recommendations) : source differente -
    # ecoute reelle de l'utilisateur (scrobbles, Navidrome -> ListenBrainz)
    # plutot que les artistes suivis dans l'app - mais memes invariants
    # (jamais True en meme temps qu'is_followed) - colonnes separees plutot
    # que reutiliser celles de Last.fm pour qu'un artiste puisse etre
    # recommande independamment par les deux sources sans que l'une n'ecrase
    # l'autre.
    is_recommended_lb: Mapped[bool] = mapped_column(Boolean, default=False)
    recommended_because_lb: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    # 3e source : artistes les plus ecoutes par les utilisateurs ListenBrainz
    # au gout proche du notre (voir scheduler.refresh_similar_users_recommendations)
    # - a la difference de is_recommended_lb, la graine est l'ecoute d'AUTRES
    # PERSONNES qui nous ressemblent, pas la notre. Memes invariants que les
    # deux colonnes ci-dessus (colonnes separees, jamais True avec is_followed).
    is_recommended_similar_users: Mapped[bool] = mapped_column(Boolean, default=False)
    recommended_because_similar_users: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    # False par defaut : un artiste juste previsualise (pas encore suivi) ne doit
    # pas apparaitre avec les notifications deja activees. Suivre un artiste passe
    # explicitement par cette valeur (voir routers/artists.py:follow_artist).
    notify_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_download: Mapped[bool] = mapped_column(Boolean, default=False)
    followed_release_types: Mapped[list[str]] = mapped_column(JSON, default=list)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    releases: Mapped[list["Release"]] = relationship(
        back_populates="artist", cascade="all, delete-orphan", order_by="desc(Release.release_date)"
    )

    @property
    def ytmusic_url(self) -> str | None:
        return f"https://music.youtube.com/channel/{self.ytmusic_browse_id}" if self.ytmusic_browse_id else None

    @property
    def album_count(self) -> int:
        return sum(1 for r in self.releases if r.release_type == ReleaseType.album)

    @property
    def release_count(self) -> int:
        return len(self.releases)

    @property
    def latest_release_date(self) -> date | None:
        dated = [r.release_date for r in self.releases if r.release_date]
        return max(dated) if dated else None


class Release(Base):
    __tablename__ = "releases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id"), index=True)

    title: Mapped[str] = mapped_column(String)
    release_type: Mapped[ReleaseType] = mapped_column(Enum(ReleaseType), default=ReleaseType.other)
    release_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    release_date_precision: Mapped[DatePrecision | None] = mapped_column(
        Enum(DatePrecision), nullable=True
    )
    cover_url: Mapped[str | None] = mapped_column(String, nullable=True)

    musicbrainz_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    deezer_id: Mapped[str | None] = mapped_column(String, nullable=True)
    lastfm_url: Mapped[str | None] = mapped_column(String, nullable=True)
    spotify_id: Mapped[str | None] = mapped_column(String, nullable=True)
    youtube_music_url: Mapped[str | None] = mapped_column(String, nullable=True)

    ownership_status: Mapped[OwnershipStatus] = mapped_column(
        Enum(OwnershipStatus), default=OwnershipStatus.unknown
    )
    download_status: Mapped[DownloadStatus] = mapped_column(
        Enum(DownloadStatus), default=DownloadStatus.not_requested
    )
    download_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    artist: Mapped["Artist"] = relationship(back_populates="releases")

    @property
    def artist_name(self) -> str:
        return self.artist.name

    @property
    def artist_image_url(self) -> str | None:
        return self.artist.image_url


class TaggingItem(Base):
    """Backlog "a redresser" : un fichier audio depose dans le dossier de
    telechargement, en attente de correction des tags et de rangement vers
    <Artiste>/<Album>. Rien n'est ecrit ni deplace tant qu'un humain n'a pas
    confirme la correspondance proposee (voir routers/tagging.py) - une
    premiere version 100% automatique produisait des doublons d'album lies a
    des tags incoherents entre pistes.

    release_id est nullable : un fichier dont le dossier ne correspond a aucun
    artiste suivi (telechargement manuel, artiste pas encore suivi...) reste
    "non identifie" - comme les clusters non identifies de Picard - jusqu'a ce
    qu'un humain associe le dossier a une release via une recherche MusicBrainz
    manuelle (POST /api/tagging/identify)."""

    __tablename__ = "tagging_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    release_id: Mapped[int | None] = mapped_column(ForeignKey("releases.id"), index=True, nullable=True)

    # Chemin absolu cote conteneur "releases" : sert de cle de deduplication au scan.
    source_path: Mapped[str] = mapped_column(String, unique=True)
    original_filename: Mapped[str] = mapped_column(String)
    # Dossier de PREMIER niveau sous tagging_downloads_path (ex: "the prodigy"),
    # fige a la creation par scan_downloads_root - pas recalcule a la volee, pour
    # rester correct meme si le fichier est range plus profondement (ex:
    # Artiste/Album/piste.mp3) que ce que reverrait un simple basename(dirname()).
    # "" est une valeur legitime (fichiers "en vrac" a la racine, voir
    # LOOSE_FILES_FOLDER) : delibrement PAS de default= ici, pour que
    # db._backfill_tagging_source_folder() puisse distinguer une ligne jamais
    # migree (NULL) d'un vrai groupe "en vrac" (""), voir ce module pour le detail.
    source_folder: Mapped[str] = mapped_column(String)

    status: Mapped[TaggingStatus] = mapped_column(Enum(TaggingStatus), default=TaggingStatus.needs_review)

    suggested_track_title: Mapped[str | None] = mapped_column(String, nullable=True)
    suggested_track_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    suggested_disc_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    match_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    target_path: Mapped[str | None] = mapped_column(String, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    release: Mapped["Release | None"] = relationship()

    @property
    def artist_name(self) -> str | None:
        return self.release.artist.name if self.release else None

    @property
    def release_title(self) -> str | None:
        return self.release.title if self.release else None


class Settings(Base):
    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)

    metube_url: Mapped[str | None] = mapped_column(String, nullable=True)
    # URL jointe depuis le navigateur (peut differer de metube_url, qui est l'URL
    # interne au reseau Docker utilisee par le backend pour parler a MeTube).
    metube_public_url: Mapped[str | None] = mapped_column(String, nullable=True)

    navidrome_url: Mapped[str | None] = mapped_column(String, nullable=True)
    navidrome_username: Mapped[str | None] = mapped_column(String, nullable=True)
    navidrome_password: Mapped[str | None] = mapped_column(String, nullable=True)

    lastfm_api_key: Mapped[str | None] = mapped_column(String, nullable=True)
    lastfm_api_secret: Mapped[str | None] = mapped_column(String, nullable=True)
    # Remplis uniquement par le flux de connexion (POST .../lastfm-auth-finish),
    # jamais directement via PUT /settings - voir routers/settings.py.
    lastfm_session_key: Mapped[str | None] = mapped_column(String, nullable=True)
    lastfm_username: Mapped[str | None] = mapped_column(String, nullable=True)

    smtp_host: Mapped[str | None] = mapped_column(String, nullable=True)
    smtp_port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    smtp_user: Mapped[str | None] = mapped_column(String, nullable=True)
    smtp_password: Mapped[str | None] = mapped_column(String, nullable=True)
    smtp_from: Mapped[str | None] = mapped_column(String, nullable=True)
    smtp_to: Mapped[str | None] = mapped_column(String, nullable=True)
    notify_email_enabled: Mapped[bool] = mapped_column(Boolean, default=False)

    pushbullet_token: Mapped[str | None] = mapped_column(String, nullable=True)
    notify_pushbullet_enabled: Mapped[bool] = mapped_column(Boolean, default=False)

    scan_cron: Mapped[str] = mapped_column(String, default="0 6 * * *")
    lastfm_recommendations_cron: Mapped[str] = mapped_column(String, default="0 3 * * *")
    # Nom d'utilisateur ListenBrainz (pas de cle API/token : les stats et
    # recommandations d'un utilisateur sont publiques par defaut sur
    # listenbrainz.org, voir services/listenbrainz.py) - Navidrome doit deja
    # scrobbler vers ce compte pour que des recommandations existent.
    listenbrainz_username: Mapped[str | None] = mapped_column(String, nullable=True)
    listenbrainz_recommendations_cron: Mapped[str] = mapped_column(String, default="0 3 * * *")

    calendar_token: Mapped[str | None] = mapped_column(String, nullable=True)

    # Chemins (cote conteneur "releases") utilises par le pipeline de redressage
    # metadata post-telechargement : ou scanner les fichiers deposes par MeTube,
    # et ou ranger la bibliotheque une fois les tags corriges.
    tagging_downloads_path: Mapped[str] = mapped_column(String, default="/music/youtube")
    tagging_library_path: Mapped[str] = mapped_column(String, default="/music")

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class AppUser(Base):
    __tablename__ = "app_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token: Mapped[str] = mapped_column(String, unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class LyricsStatus(str, enum.Enum):
    missing = "missing"
    plain = "plain"
    synced = "synced"


class LyricsTrack(Base):
    """Inventaire des paroles de la bibliotheque (voir services/lyrics.py) - une
    ligne par fichier audio, rafraichie par le scan de l'onglet Lyrics. Le
    scan est incremental : file_mtime/sidecar_mtime permettent de ne relire
    les tags que des fichiers modifies depuis le passage precedent."""

    __tablename__ = "lyrics_tracks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    path: Mapped[str] = mapped_column(String, unique=True, index=True)
    artist: Mapped[str | None] = mapped_column(String, nullable=True)
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    album: Mapped[str | None] = mapped_column(String, nullable=True)
    duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[LyricsStatus] = mapped_column(Enum(LyricsStatus), default=LyricsStatus.missing, index=True)
    # "embedded" (tag dans le fichier), "lrc"/"txt" (fichier a cote de la piste)
    source: Mapped[str | None] = mapped_column(String, nullable=True)
    file_mtime: Mapped[float] = mapped_column(Float, default=0)
    sidecar_mtime: Mapped[float] = mapped_column(Float, default=0)
    scanned_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    # Derniere tentative de recuperation lrclib (avec ou sans succes) - evite
    # de re-solliciter lrclib a chaque mise a jour pour des titres introuvables.
    lookup_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    lookup_result: Mapped[str | None] = mapped_column(String, nullable=True)
    # Renseignes quand lookup_result == "error" : categorie (regroupable dans
    # l'UI, ex: "HTTP 429 lrclib") et message brut de l'exception.
    lookup_error: Mapped[str | None] = mapped_column(String, nullable=True)
    lookup_error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)


class WrapPeriodType(str, enum.Enum):
    year = "year"
    month = "month"


class WrapStatus(str, enum.Enum):
    generating = "generating"
    done = "done"
    error = "error"


class Wrap(Base):
    """Bilan d'ecoute façon "Spotify Wrapped" (story interactive + playlist
    Navidrome associee) sur l'annee ou le mois calendaire precedent - voir
    services/wrap_stats.py. stats_json porte tout ce qu'il faut pour rendre
    la story cote frontend (voir components/WrapStoryPlayer.tsx), y compris
    les images/pistes audio resolues a la generation. Genere en tache de
    fond (voir routers/wrap.py), d'ou le statut : la ligne existe des la
    requete POST, avant que les donnees ne soient pretes."""

    __tablename__ = "wraps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    period_type: Mapped[WrapPeriodType] = mapped_column(Enum(WrapPeriodType))
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    status: Mapped[WrapStatus] = mapped_column(Enum(WrapStatus), default=WrapStatus.generating)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    navidrome_playlist_id: Mapped[str | None] = mapped_column(String, nullable=True)
    stats_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    # Pour quel utilisateur Navidrome (voir NavidromeUserMapping) - nullable :
    # un wrap sans choix explicite reste rattache au reglage ListenBrainz
    # global (comportement d'avant cette fonctionnalite). Fait partie de la
    # cle d'unicite "periode deja generee" (voir routers/wrap.py:create_wrap)
    # pour que deux utilisateurs aient chacun leur propre wrap sans s'ecraser.
    navidrome_username: Mapped[str | None] = mapped_column(String, nullable=True)


class NavidromeUserMapping(Base):
    """Associe un compte Navidrome (plusieurs possibles - foyer multi-
    utilisateurs) a son propre compte ListenBrainz, pour generer un Wrap ou
    rafraichir les recommandations d'artistes "pour" une personne precise,
    plutot que le seul reglage ListenBrainz global (Settings, toujours
    partage par toute l'installation). Synchronisee depuis la vraie liste
    des utilisateurs Navidrome (API native /api/user - voir
    services/navidrome.py:get_users) a chaque consultation des Reglages."""

    __tablename__ = "navidrome_user_mappings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    navidrome_username: Mapped[str] = mapped_column(String, unique=True)
    listenbrainz_username: Mapped[str | None] = mapped_column(String, nullable=True)
