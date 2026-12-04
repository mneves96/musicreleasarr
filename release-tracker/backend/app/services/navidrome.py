"""Client Subsonic pour interroger la bibliotheque Navidrome et savoir si une
release est deja possedee (pas d'acces disque direct, tout passe par l'API)."""

import hashlib
import secrets
from urllib.parse import urlencode

import httpx

from ..matching import similarity

API_VERSION = "1.16.1"
CLIENT_NAME = "MusicReleasarr"

TITLE_THRESHOLD = 0.85
ARTIST_THRESHOLD = 0.8


def _auth_params(username: str, password: str) -> dict:
    salt = secrets.token_hex(6)
    token = hashlib.md5((password + salt).encode("utf-8")).hexdigest()
    return {
        "u": username,
        "t": token,
        "s": salt,
        "v": API_VERSION,
        "c": CLIENT_NAME,
        "f": "json",
    }


def ping(base_url: str, username: str, password: str) -> tuple[bool, str]:
    try:
        resp = httpx.get(
            f"{base_url.rstrip('/')}/rest/ping.view",
            params=_auth_params(username, password),
            timeout=10,
        )
        resp.raise_for_status()
        body = resp.json().get("subsonic-response", {})
        if body.get("status") == "ok":
            return True, "Connexion Navidrome OK"
        error = body.get("error", {}).get("message", "erreur inconnue")
        return False, f"Navidrome a répondu une erreur : {error}"
    except httpx.HTTPError as exc:
        return False, f"Impossible de joindre Navidrome : {exc}"


def find_matching_album(
    base_url: str, username: str, password: str, artist_name: str, album_title: str
) -> dict | None:
    resp = httpx.get(
        f"{base_url.rstrip('/')}/rest/search3.view",
        params={
            **_auth_params(username, password),
            "query": album_title,
            "albumCount": 20,
            "artistCount": 0,
            "songCount": 0,
        },
        timeout=10,
    )
    resp.raise_for_status()
    body = resp.json().get("subsonic-response", {})
    albums = body.get("searchResult3", {}).get("album", [])

    for album in albums:
        title_score = similarity(album_title, album.get("name", ""))
        artist_score = similarity(artist_name, album.get("artist", ""))
        if title_score >= TITLE_THRESHOLD and artist_score >= ARTIST_THRESHOLD:
            return album
    return None


def album_exists(base_url: str, username: str, password: str, artist_name: str, album_title: str) -> bool:
    return find_matching_album(base_url, username, password, artist_name, album_title) is not None


def find_matching_song(
    base_url: str, username: str, password: str, artist_name: str, track_title: str
) -> dict | None:
    """Meme principe que find_matching_album mais pour une piste - utilise
    pour reconstituer une playlist Navidrome a partir de titres scrobbles
    (voir services/wrap_stats.py)."""
    resp = httpx.get(
        f"{base_url.rstrip('/')}/rest/search3.view",
        params={
            **_auth_params(username, password),
            "query": track_title,
            "albumCount": 0,
            "artistCount": 0,
            "songCount": 20,
        },
        timeout=10,
    )
    resp.raise_for_status()
    body = resp.json().get("subsonic-response", {})
    songs = body.get("searchResult3", {}).get("song", [])

    for song in songs:
        title_score = similarity(track_title, song.get("title", ""))
        artist_score = similarity(artist_name, song.get("artist", ""))
        if title_score >= TITLE_THRESHOLD and artist_score >= ARTIST_THRESHOLD:
            return song
    return None


def find_matching_artist(base_url: str, username: str, password: str, artist_name: str) -> dict | None:
    """Meme principe que find_matching_album mais pour un artiste - utilise
    pour recuperer sa pochette (champ coverArt, deja alimentee par Navidrome
    - mosaique d'albums ou image resolue par ses propres moyens) plutot que
    de dependre de l'API Last.fm (voir routers/wrap.py:_enrich_media)."""
    resp = httpx.get(
        f"{base_url.rstrip('/')}/rest/search3.view",
        params={**_auth_params(username, password), "query": artist_name, "albumCount": 0, "artistCount": 20, "songCount": 0},
        timeout=10,
    )
    resp.raise_for_status()
    body = resp.json().get("subsonic-response", {})
    artists = body.get("searchResult3", {}).get("artist", [])

    for artist in artists:
        if similarity(artist_name, artist.get("name", "")) >= ARTIST_THRESHOLD:
            return artist
    return None


def create_playlist(base_url: str, username: str, password: str, name: str, song_ids: list[str]) -> str | None:
    """Cree une playlist Navidrome avec les pistes donnees (songId repete une
    fois par id - httpx encode nativement une valeur de type list ainsi,
    meme mecanisme que artist_mbids dans services/listenbrainz.py). Renvoie
    l'id de la playlist creee, ou None si Navidrome n'en a pas renvoye."""
    resp = httpx.get(
        f"{base_url.rstrip('/')}/rest/createPlaylist.view",
        params={**_auth_params(username, password), "name": name, "songId": song_ids},
        timeout=15,
    )
    resp.raise_for_status()
    body = resp.json().get("subsonic-response", {})
    return body.get("playlist", {}).get("id")


def delete_playlist(base_url: str, username: str, password: str, playlist_id: str) -> None:
    httpx.get(
        f"{base_url.rstrip('/')}/rest/deletePlaylist.view",
        params={**_auth_params(username, password), "id": playlist_id},
        timeout=15,
    )


def set_playlist_public(base_url: str, username: str, password: str, playlist_id: str) -> None:
    """Rend une playlist visible par TOUS les utilisateurs Navidrome, pas
    juste celui qui l'a creee (toujours le compte admin stocke dans les
    Reglages ici - aucune des deux API Navidrome ne permet de creer une
    playlist "en tant que" un autre utilisateur, verifie dans son code
    source). createPlaylist.view n'a pas de parametre "public" a la
    creation - 2e appel necessaire."""
    httpx.get(
        f"{base_url.rstrip('/')}/rest/updatePlaylist.view",
        params={**_auth_params(username, password), "playlistId": playlist_id, "public": "true"},
        timeout=15,
    )


def get_song(base_url: str, username: str, password: str, song_id: str) -> dict | None:
    """Lecture directe d'une piste par son id (pas de recherche floue,
    contrairement a find_matching_song) - utilise pour relire sa duree avant
    de couper un extrait audio (voir services/wrap_audio.py)."""
    resp = httpx.get(
        f"{base_url.rstrip('/')}/rest/getSong.view",
        params={**_auth_params(username, password), "id": song_id},
        timeout=10,
    )
    resp.raise_for_status()
    body = resp.json().get("subsonic-response", {})
    return body.get("song")


def stream_url(base_url: str, username: str, password: str, song_id: str) -> str:
    """URL signee rest/stream.view pour une piste - ne telecharge rien,
    ffmpeg lit directement ce flux HTTP (voir services/wrap_audio.py)."""
    params = {**_auth_params(username, password), "id": song_id}
    return f"{base_url.rstrip('/')}/rest/stream.view?{urlencode(params)}"


def _raise_with_body(resp: httpx.Response) -> None:
    """Comme raise_for_status(), mais inclut le corps de la reponse dans le
    message - sans ca, une erreur de l'API native de Navidrome (ex. "Not
    authenticated", "artwork upload is disabled") finissait en traceback
    generique cote serveur sans jamais dire CE que Navidrome avait repondu
    (vecu avec le mauvais en-tete d'authentification, corrige depuis)."""
    if resp.status_code >= 400:
        raise RuntimeError(f"Navidrome a répondu {resp.status_code} : {resp.text[:300]}")


def _native_login(base_url: str, username: str, password: str) -> str | None:
    """Jeton JWT pour l'API native de Navidrome (son propre /auth/login, pas
    Subsonic) - necessaire pour des operations que Subsonic n'expose pas,
    comme la pochette d'une playlist (voir upload_playlist_image)."""
    resp = httpx.post(f"{base_url.rstrip('/')}/auth/login", json={"username": username, "password": password}, timeout=10)
    _raise_with_body(resp)
    return resp.json().get("token")


def get_users(base_url: str, username: str, password: str) -> list[dict]:
    """Liste TOUS les utilisateurs du serveur Navidrome - le Subsonic
    getUsers.view ne renvoie en realite QUE le compte authentifie (verifie
    dans le code source, confirme par les tests de Navidrome lui-meme :
    toujours exactement 1 resultat, malgre le nom de l'endpoint). La vraie
    liste n'existe que sur l'API native (admin requis), meme mecanisme JWT/
    en-tete que upload_playlist_image ci-dessous. Sans parametre de
    pagination, Navidrome renvoie tout (pas de page par defaut)."""
    token = _native_login(base_url, username, password)
    if not token:
        return []
    resp = httpx.get(f"{base_url.rstrip('/')}/api/user", headers={"X-ND-Authorization": f"Bearer {token}"}, timeout=15)
    _raise_with_body(resp)
    return resp.json() or []


def upload_playlist_image(base_url: str, username: str, password: str, playlist_id: str, image_bytes: bytes) -> None:
    """Definit la pochette d'une playlist via l'API native (pas Subsonic, qui
    n'a rien d'equivalent) - voir services/wrap_cover.py pour l'image
    generee et routers/wrap.py pour l'appel (best-effort, la playlist reste
    valide meme sans pochette custom - Navidrome en genere deja une par
    defaut, une mosaique des premieres pochettes d'album)."""
    token = _native_login(base_url, username, password)
    if not token:
        return
    # L'API native de Navidrome n'accepte PAS l'en-tete standard Authorization
    # pour son JWT - verifie dans son code source (server/auth.go) : seul un
    # en-tete custom "X-ND-Authorization" (meme prefixe "Bearer ") est
    # reconnu, sinon 401 "Not authenticated" silencieusement avale ici.
    resp = httpx.post(
        f"{base_url.rstrip('/')}/api/playlist/{playlist_id}/image",
        headers={"X-ND-Authorization": f"Bearer {token}"},
        files={"image": ("cover.jpg", image_bytes, "image/jpeg")},
        timeout=15,
    )
    _raise_with_body(resp)


def get_owned_track_titles(
    base_url: str, username: str, password: str, artist_name: str, album_title: str
) -> list[str] | None:
    """Titres des pistes reellement presentes dans Navidrome pour l'album
    correspondant, pour comparer piste par piste (pas juste au niveau album).
    None si aucun album correspondant n'a ete trouve (a distinguer d'une liste
    vide, qui signifierait un album trouve mais sans pistes indexees)."""
    album = find_matching_album(base_url, username, password, artist_name, album_title)
    if album is None:
        return None

    resp = httpx.get(
        f"{base_url.rstrip('/')}/rest/getAlbum.view",
        params={**_auth_params(username, password), "id": album["id"]},
        timeout=10,
    )
    resp.raise_for_status()
    body = resp.json().get("subsonic-response", {})
    songs = body.get("album", {}).get("song", [])
    return [s.get("title", "") for s in songs if s.get("title")]


def get_starred_artists(base_url: str, username: str, password: str) -> list[str]:
    """Noms des artistes marques favoris ("starred") dans Navidrome."""
    resp = httpx.get(
        f"{base_url.rstrip('/')}/rest/getStarred2.view",
        params=_auth_params(username, password),
        timeout=15,
    )
    resp.raise_for_status()
    body = resp.json().get("subsonic-response", {})
    artists = body.get("starred2", {}).get("artist", [])
    return [a["name"] for a in artists if a.get("name")]


def get_starred(base_url: str, username: str, password: str) -> dict:
    """Contenu complet marque favori ("starred") dans Navidrome - artistes,
    albums et morceaux - utilise pour la section "Favoris" de l'onglet
    Navidrome (voir routers/navidrome.py:starred), a la difference de
    get_starred_artists ci-dessus (ne garde que les noms d'artiste, utilise
    pour l'import automatique en tant qu'artistes suivis)."""
    resp = httpx.get(
        f"{base_url.rstrip('/')}/rest/getStarred2.view",
        params=_auth_params(username, password),
        timeout=15,
    )
    resp.raise_for_status()
    body = resp.json().get("subsonic-response", {})
    starred = body.get("starred2", {})
    return {
        "artists": starred.get("artist", []),
        "albums": starred.get("album", []),
        "song_count": len(starred.get("song", [])),
    }


def get_library_stats(base_url: str, username: str, password: str) -> dict:
    """Nombre d'artistes/albums indexes - pas d'endpoint Subsonic dedie aux
    statistiques globales, on derive donc ces totaux de getArtists (ID3),
    dont chaque entree porte deja son nombre d'albums."""
    resp = httpx.get(
        f"{base_url.rstrip('/')}/rest/getArtists.view",
        params=_auth_params(username, password),
        timeout=15,
    )
    resp.raise_for_status()
    body = resp.json().get("subsonic-response", {})
    indexes = body.get("artists", {}).get("index", [])

    artist_count = 0
    album_count = 0
    for index in indexes:
        for artist in index.get("artist", []):
            artist_count += 1
            album_count += artist.get("albumCount") or 0

    return {"artist_count": artist_count, "album_count": album_count}


def get_scan_status(base_url: str, username: str, password: str) -> dict:
    resp = httpx.get(
        f"{base_url.rstrip('/')}/rest/getScanStatus.view",
        params=_auth_params(username, password),
        timeout=10,
    )
    resp.raise_for_status()
    body = resp.json().get("subsonic-response", {})
    status = body.get("scanStatus", {})
    return {"scanning": bool(status.get("scanning")), "count": status.get("count")}


def start_scan(base_url: str, username: str, password: str, full: bool = False) -> tuple[bool, str]:
    """Lance un scan de la bibliotheque. fullScan=true (extension Navidrome au-
    dela du Subsonic standard) force une reverification complete de chaque
    fichier plutot que les seuls ajouts/changements recents - c'est aussi ce
    qui fait disparaitre de la base les entrees dont le fichier n'existe plus
    sur le disque (pas d'endpoint Subsonic dedie a un "nettoyage" separe : un
    scan complet fait office de nettoyage des fichiers manquants, meme
    principe que les deux boutons "Scan"/"Full scan" de l'interface native de
    Navidrome)."""
    try:
        params = _auth_params(username, password)
        if full:
            params["fullScan"] = "true"
        resp = httpx.get(f"{base_url.rstrip('/')}/rest/startScan.view", params=params, timeout=15)
        resp.raise_for_status()
        body = resp.json().get("subsonic-response", {})
        if body.get("status") == "ok":
            return True, "Scan complet lancé" if full else "Scan lancé"
        error = body.get("error", {}).get("message", "erreur inconnue")
        return False, f"Navidrome a répondu une erreur : {error}"
    except httpx.HTTPError as exc:
        return False, f"Impossible de joindre Navidrome : {exc}"


def get_now_playing(base_url: str, username: str, password: str) -> list[dict]:
    """Sessions d'ecoute actuellement actives (tous utilisateurs Navidrome
    confondus) - endpoint Subsonic standard, expire automatiquement cote
    serveur Navidrome des qu'un lecteur arrete de reporter sa position."""
    resp = httpx.get(
        f"{base_url.rstrip('/')}/rest/getNowPlaying.view",
        params=_auth_params(username, password),
        timeout=10,
    )
    resp.raise_for_status()
    body = resp.json().get("subsonic-response", {})
    return body.get("nowPlaying", {}).get("entry", [])


def get_recently_played(base_url: str, username: str, password: str, size: int = 20) -> list[dict]:
    """Albums les plus recemment ecoutes (type=recent, extension standard de
    getAlbumList2) - le Subsonic API n'expose pas de journal d'ecoute piste
    par piste/session par session, ceci en est l'equivalent le plus proche
    documente et stable."""
    resp = httpx.get(
        f"{base_url.rstrip('/')}/rest/getAlbumList2.view",
        params={**_auth_params(username, password), "type": "recent", "size": str(size)},
        timeout=15,
    )
    resp.raise_for_status()
    body = resp.json().get("subsonic-response", {})
    return body.get("albumList2", {}).get("album", [])


def get_recently_added(base_url: str, username: str, password: str, size: int = 5) -> list[dict]:
    """Albums les plus recemment ajoutes a la bibliotheque (type=newest,
    extension standard de getAlbumList2, trie par date d'ajout/indexation) -
    utilise pour le widget "Ajouts recents" du tableau de bord, a la
    difference de get_recently_played (type=recent) qui trie par derniere
    ecoute plutot que par date d'ajout."""
    resp = httpx.get(
        f"{base_url.rstrip('/')}/rest/getAlbumList2.view",
        params={**_auth_params(username, password), "type": "newest", "size": str(size)},
        timeout=15,
    )
    resp.raise_for_status()
    body = resp.json().get("subsonic-response", {})
    return body.get("albumList2", {}).get("album", [])


def get_genres(base_url: str, username: str, password: str) -> list[dict]:
    """Genres connus de la bibliotheque avec leur nombre de morceaux/albums -
    endpoint Subsonic standard, agrege sur toute la bibliotheque (pas par
    utilisateur), utilise pour le widget "genres les plus representes" du
    tableau de bord."""
    resp = httpx.get(
        f"{base_url.rstrip('/')}/rest/getGenres.view",
        params=_auth_params(username, password),
        timeout=15,
    )
    resp.raise_for_status()
    body = resp.json().get("subsonic-response", {})
    return body.get("genres", {}).get("genre", [])


_SONG_COUNT_PAGE_SIZE = 500


def get_song_count(base_url: str, username: str, password: str) -> int:
    """Nombre total de morceaux indexes - pas d'endpoint Subsonic dedie (comme
    get_library_stats pour artistes/albums), derive ici en paginant
    getAlbumList2 (tri alphabetique, le plus stable page a page) et en
    sommant songCount par album plutot que de tout re-parcourir cote
    artiste/album (chaque album ne porte son songCount qu'a ce niveau)."""
    total = 0
    offset = 0
    while True:
        resp = httpx.get(
            f"{base_url.rstrip('/')}/rest/getAlbumList2.view",
            params={
                **_auth_params(username, password),
                "type": "alphabeticalByName",
                "size": str(_SONG_COUNT_PAGE_SIZE),
                "offset": str(offset),
            },
            timeout=15,
        )
        resp.raise_for_status()
        body = resp.json().get("subsonic-response", {})
        albums = body.get("albumList2", {}).get("album", [])
        total += sum(a.get("songCount") or 0 for a in albums)
        if len(albums) < _SONG_COUNT_PAGE_SIZE:
            break
        offset += _SONG_COUNT_PAGE_SIZE
    return total


def get_album_decades(base_url: str, username: str, password: str) -> dict[str, int]:
    """Nombre d'albums par decennie de sortie ("year" de chaque album, tel
    qu'indexe par Navidrome depuis les tags du fichier) - meme principe de
    pagination que get_song_count (une passe complete sur la bibliotheque),
    utilise pour le petit histogramme "Repartition par decennie" de l'onglet
    Navidrome. Les albums sans annee connue (tag manquant) sont ignores
    plutot que comptes dans un seau "inconnu" qui n'apporterait rien a un
    histogramme centre sur le temps."""
    counts: dict[str, int] = {}
    offset = 0
    while True:
        resp = httpx.get(
            f"{base_url.rstrip('/')}/rest/getAlbumList2.view",
            params={
                **_auth_params(username, password),
                "type": "alphabeticalByName",
                "size": str(_SONG_COUNT_PAGE_SIZE),
                "offset": str(offset),
            },
            timeout=15,
        )
        resp.raise_for_status()
        body = resp.json().get("subsonic-response", {})
        albums = body.get("albumList2", {}).get("album", [])
        for a in albums:
            year = a.get("year")
            if not year:
                continue
            decade = f"{(int(year) // 10) * 10}s"
            counts[decade] = counts.get(decade, 0) + 1
        if len(albums) < _SONG_COUNT_PAGE_SIZE:
            break
        offset += _SONG_COUNT_PAGE_SIZE
    return counts


def get_cover_art(base_url: str, username: str, password: str, cover_id: str) -> tuple[bytes, str]:
    """Image brute (bytes, content-type) d'une cover Navidrome - l'auth
    Subsonic est signee (salt+token), le frontend ne peut donc pas construire
    l'URL lui-meme ; ce backend sert de proxy (voir routers/navidrome.py)."""
    resp = httpx.get(
        f"{base_url.rstrip('/')}/rest/getCoverArt.view",
        params={**_auth_params(username, password), "id": cover_id},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.content, resp.headers.get("content-type", "image/jpeg")
