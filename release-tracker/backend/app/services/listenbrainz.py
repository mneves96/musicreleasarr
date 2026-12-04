"""Client ListenBrainz : source de recommandation basee sur l'ecoute reelle de
l'utilisateur (scrobbles), contrairement a Last.fm/MusicBrainz dans ce projet
qui partent toutes deux des artistes suivis dans l'app. Navidrome sait deja
scrobbler nativement vers ListenBrainz - voir scheduler.refresh_listenbrainz_recommendations.

Tout est public en lecture sur listenbrainz.org (stats, recommandations) tant
que le profil de l'utilisateur n'est pas explicitement passe en prive : aucun
token n'est necessaire ici, juste le nom d'utilisateur (voir Reglages >
ListenBrainz). Un token ne serait requis que pour soumettre des ecoutes
(scrobbling), deja fait par Navidrome directement - inutile de dupliquer ca.
"""

import logging

import httpx

logger = logging.getLogger("dedieufy.listenbrainz")

API_BASE_URL = "https://api.listenbrainz.org"
LABS_BASE_URL = "https://labs.api.listenbrainz.org"

# Algorithme de similarite propose par l'API Labs (base sur les sessions
# d'ecoute reelles de l'ensemble des utilisateurs ListenBrainz, pas un simple
# partage de tags/genre) - une des configurations documentees/utilisees par
# listenbrainz.org lui-meme pour sa page "Similar artists".
SIMILAR_ARTISTS_ALGORITHM = (
    "session_based_days_7500_session_300_contribution_5_threshold_10_limit_100_filter_True_skip_30"
)


def get_listen_count(username: str) -> int | None:
    """Nombre total d'ecoutes (scrobbles) enregistrees pour ce compte - utilise
    pour le widget "Scrobbling" du tableau de bord (voir routers/scrobbling.py).
    None si l'utilisateur n'existe pas/est injoignable, a distinguer de 0
    (compte existant mais sans ecoute)."""
    resp = httpx.get(f"{API_BASE_URL}/1/user/{username}/listen-count", timeout=15)
    if resp.status_code != 200:
        return None
    return ((resp.json() or {}).get("payload") or {}).get("count")


LISTENS_PAGE_SIZE = 100


def get_listens(username: str, min_ts: int, max_ts: int) -> list[dict]:
    """Journal brut des ecoutes (pas les stats agregees ci-dessous) entre deux
    timestamps unix - utilise pour les stats exactes d'une periode
    calendaire donnee (voir services/wrap_stats.py), que les endpoints
    /1/stats/* (fenetres glissantes, pas calees sur le calendrier) ne
    permettent pas de reconstituer avec precision.

    Pagine en avancant min_ts, PAS en reculant max_ts : verifie manuellement
    (curl) que quand min_ts ET max_ts sont fournis ensemble, l'API ancre la
    page sur min_ts (renvoie le prochain lot d'ecoutes juste apres min_ts,
    quasi independamment de max_ts) plutot que de renvoyer les plus recentes
    juste avant max_ts - une premiere version qui reculait max_ts ne
    recuperait donc que la toute premiere page et stoppait aussitot apres
    (crue "complete" a tort des la 1ere iteration).

    Leve sur toute erreur HTTP survenant sur la 1ere page (vraie erreur -
    cle/utilisateur invalide, service injoignable - qui doit remonter dans
    error_message du wrap plutot que se deguiser en periode vide, meme
    raisonnement que lastfm.get_recent_tracks). Au-dela de la 1ere page,
    une periode d'un an peut demander des dizaines de pages successives pour
    un gros historique (100 ecoutes/page) - une seule requete lente/qui
    echoue en cours de route ne doit pas faire perdre tout ce qui a deja ete
    recupere : on s'arrete alors avec les resultats obtenus jusque-la plutot
    que d'echouer toute la generation du wrap pour un simple alea reseau."""
    listens: list[dict] = []
    cursor = min_ts
    while cursor < max_ts:
        try:
            resp = httpx.get(
                f"{API_BASE_URL}/1/user/{username}/listens",
                params={"min_ts": cursor, "max_ts": max_ts, "count": LISTENS_PAGE_SIZE},
                timeout=30,
            )
            resp.raise_for_status()
        except httpx.HTTPError:
            if not listens:
                raise
            logger.warning("get_listens interrompu en cours de pagination pour %s, %d écoutes déjà récupérées", username, len(listens), exc_info=True)
            break
        page = ((resp.json() or {}).get("payload") or {}).get("listens", [])
        if not page:
            break
        listens.extend(page)
        newest = max(item["listened_at"] for item in page)
        if len(page) < LISTENS_PAGE_SIZE:
            break
        cursor = newest + 1
    return listens


def get_top_artists(username: str, count: int = 25, range_: str = "all_time") -> list[dict]:
    """Artistes les plus reellement ecoutes (pas suivis dans l'app) par
    l'utilisateur ListenBrainz sur la periode donnee - sert de graine pour les
    recommandations (voir get_recommendations_from_scrobbles ci-dessous).
    "all_time" par defaut plutot que "year" : un scrobbling tout juste active
    (cas courant ici, voir Reglages) n'a encore que quelques semaines/mois de
    donnees, insuffisant pour "year"/"month" qui peuvent alors renvoyer une
    liste vide meme avec un historique riche par ailleurs. Renvoie une liste
    vide si l'utilisateur n'existe pas/n'a pas encore assez d'ecoutes traitees
    (ListenBrainz recalcule ces stats periodiquement, pas en temps reel)."""
    resp = httpx.get(
        f"{API_BASE_URL}/1/stats/user/{username}/artists",
        params={"count": count, "range": range_},
        timeout=15,
    )
    if resp.status_code != 200:
        return []
    return ((resp.json() or {}).get("payload") or {}).get("artists", [])


def get_similar_artists(artist_mbids: list[str]) -> list[dict]:
    """Artistes similaires (algorithme collaboratif ListenBrainz) pour un ou
    plusieurs artistes de reference a la fois - la Labs API veut le parametre
    "artist_mbids" repete une fois par mbid (?artist_mbids=X&artist_mbids=Y),
    PAS une liste jointe par des virgules (verifie manuellement : renvoie une
    erreur 400 "not a valid uuid" sinon, le tout premier segment de la chaine
    jointe echouant la validation UUID) - httpx encode nativement une valeur
    de type list ainsi. Une seule requete pour tous les artistes a la fois,
    contrairement a l'API MusicBrainz (1 requete/artiste, throttlee a 1/s) :
    pas de limite equivalente ici a MAX_RECOMMENDATION_MBID_RESOLUTIONS.
    Chaque resultat porte un champ "reference_mbid" indiquant de quel artiste
    de depart il a ete calcule."""
    if not artist_mbids:
        return []
    resp = httpx.get(
        f"{LABS_BASE_URL}/similar-artists/json",
        params={"artist_mbids": artist_mbids, "algorithm": SIMILAR_ARTISTS_ALGORITHM},
        timeout=15,
    )
    if resp.status_code != 200:
        return []
    return resp.json() or []


# Periodes cumulees pour constituer les graines - pas seulement "all_time" :
# sur un compte dont l'ecoute est concentree sur une poignee d'artistes en
# tout temps mais plus variee recemment, se limiter a all_time ne fait
# remonter des recommandations que par rapport a ces quelques artistes-la,
# peu diverses. L'union des trois periodes elargit le bassin de graines et
# fait apparaitre des artistes ecoutes recemment (semaine/mois) qui n'auraient
# jamais perce le classement all_time.
SEED_RANGES = ("week", "month", "all_time")


def get_recommendations_from_scrobbles(username: str, seed_count: int = 25, limit: int = 50) -> list[dict]:
    """Agrege top artistes reellement ecoutes sur plusieurs periodes
    (get_top_artists) -> artistes similaires (get_similar_artists) - meme
    principe que lastfm.get_similar_to_followed, mais la "graine" est ici
    l'ecoute reelle de l'utilisateur plutot que les artistes suivis dans
    l'app : peut faire remonter des artistes tres ecoutes sans avoir ete
    explicitement suivis. Chaque entree du resultat garde la trace du/des
    artiste(s) le/les plus ecoute(s) qui l'ont fait remonter (cle "sources",
    triee par contribution decroissante), pour affichage "Base sur : ..."
    cote frontend.

    La contribution de chaque graine est normalisee par son propre score
    maximum (0-1) avant d'etre sommee par candidat, plutot que de sommer les
    scores bruts de l'API : ceux-ci sont des comptages de sessions d'ecoute
    co-occurentes, dont l'ordre de grandeur suit surtout la popularite
    generale de la graine - sans normalisation, quelques graines tres
    populaires (typiquement issues de all_time) ecrasaient systematiquement
    les recommandations issues de graines plus confidentielles (typiquement
    issues de week/month), rendant le resultat final peu divers meme avec un
    bassin de graines elargi."""
    seeds: dict[str, dict] = {}
    for range_ in SEED_RANGES:
        for a in get_top_artists(username, count=seed_count, range_=range_):
            mbid = a.get("artist_mbid")
            if mbid and mbid not in seeds:
                seeds[mbid] = a
    if not seeds:
        return []

    similar = get_similar_artists(list(seeds.keys()))

    # La Labs API renvoie parfois plusieurs lignes identiques pour la meme
    # paire (reference, candidat) - verifie manuellement, comportement non
    # documente - sans dedup ici, une seule paire pouvait a la fois fausser le
    # score agrege (compte plusieurs fois) et polluer l'affichage "Base sur :
    # X, X, X..." cote frontend.
    seen_pairs: set[tuple[str, str]] = set()
    by_reference: dict[str, list[dict]] = {}
    for candidate in similar:
        cand_mbid = candidate.get("artist_mbid")
        cand_name = candidate.get("name")
        ref_mbid = candidate.get("reference_mbid")
        if not cand_mbid or not cand_name or cand_mbid in seeds or ref_mbid not in seeds:
            continue
        if (cand_mbid, ref_mbid) in seen_pairs:
            continue
        seen_pairs.add((cand_mbid, ref_mbid))
        by_reference.setdefault(ref_mbid, []).append(candidate)

    aggregated: dict[str, dict] = {}
    for ref_mbid, candidates in by_reference.items():
        reference = seeds[ref_mbid]
        max_score = max((c.get("score") or 0) for c in candidates) or 1
        for candidate in candidates:
            cand_mbid = candidate["artist_mbid"]
            normalized = (candidate.get("score") or 0) / max_score
            entry = aggregated.setdefault(
                cand_mbid, {"name": candidate["name"], "mbid": cand_mbid, "score": 0.0, "sources": []}
            )
            entry["score"] += normalized
            entry["sources"].append(
                {"name": reference["artist_name"], "mbid": reference["artist_mbid"], "score": normalized}
            )

    ranked = sorted(aggregated.values(), key=lambda e: e["score"], reverse=True)
    for entry in ranked:
        entry["sources"].sort(key=lambda s: s["score"], reverse=True)
    return ranked[:limit]


def get_similar_users(username: str) -> list[dict]:
    """Utilisateurs ListenBrainz au gout d'ecoute proche - public, sans auth,
    plafonne a 25 resultats cote serveur (verifie dans le code source
    ListenBrainz, pas de parametre de pagination). Renvoie [] si
    l'utilisateur n'existe pas ou n'a pas encore de similarite calculee."""
    resp = httpx.get(f"{API_BASE_URL}/1/user/{username}/similar-users", timeout=15)
    if resp.status_code != 200:
        return []
    return ((resp.json() or {}).get("payload") or [])


def get_user_recent_listens(username: str, count: int = 5) -> list[dict]:
    """Les N dernieres ecoutes d'un utilisateur (n'importe lequel - l'API est
    publique pour tous, verifie manuellement : pas de notion de
    confidentialite cote ListenBrainz aujourd'hui) - une seule page, pas
    besoin de la pagination complete de get_listens ici, juste "le plus
    recent" pour chaque utilisateur similaire (voir get_similar_users_feed)."""
    resp = httpx.get(f"{API_BASE_URL}/1/user/{username}/listens", params={"count": count}, timeout=15)
    if resp.status_code != 200:
        return []
    return ((resp.json() or {}).get("payload") or {}).get("listens", [])


SIMILAR_USERS_LIMIT = 15


def get_recommendations_from_similar_users(username: str, per_user_artist_count: int = 20, limit: int = 50) -> list[dict]:
    """Agrege les artistes les plus ecoutes (all_time) par les utilisateurs
    au gout proche du notre - different de get_recommendations_from_scrobbles
    (qui part de NOS propres artistes puis cherche des artistes similaires) :
    ici la graine, c'est l'ecoute d'AUTRES PERSONNES qui nous ressemblent.
    Meme normalisation que get_recommendations_from_scrobbles (score de
    chaque contributeur ramene a 0-1 par son propre max avant d'etre pondere
    par la similarite ListenBrainz, pour qu'un gros ecouteur ne domine pas
    juste par volume) - sources = utilisateurs ayant fait remonter l'artiste."""
    similar_users = get_similar_users(username)[:SIMILAR_USERS_LIMIT]
    if not similar_users:
        return []

    aggregated: dict[str, dict] = {}
    for su in similar_users:
        other = su.get("user_name")
        similarity = su.get("similarity") or 0
        if not other:
            continue
        artists = get_top_artists(other, count=per_user_artist_count, range_="all_time")
        if not artists:
            continue
        max_count = max((a.get("listen_count") or 0) for a in artists) or 1
        for a in artists:
            name = a.get("artist_name")
            if not name:
                continue
            normalized = (a.get("listen_count") or 0) / max_count * similarity
            key = a.get("artist_mbid") or f"name:{name.lower()}"
            entry = aggregated.setdefault(
                key, {"name": name, "mbid": a.get("artist_mbid"), "score": 0.0, "sources": []}
            )
            entry["score"] += normalized
            entry["sources"].append({"user_name": other, "score": normalized})

    ranked = sorted(aggregated.values(), key=lambda e: e["score"], reverse=True)
    for entry in ranked:
        entry["sources"].sort(key=lambda s: s["score"], reverse=True)
    return ranked[:limit]


def get_similar_users_feed(username: str, per_user_count: int = 5, limit: int = 30) -> list[dict]:
    """Equivalent fait-maison du "Network Feed" de listenbrainz.org (page
    "What are similar users listening to?") : leur propre endpoint
    (/1/user/{user}/feed/events/listens/similar) exige le token de
    l'utilisateur CIBLE et refuse tout autre utilisateur - inutilisable ici
    (on ne detient que le token de CE compte, pas celui de ses utilisateurs
    similaires). Reconstruit la meme idee avec deux endpoints publics :
    similar-users + listens (chacun deja utilisable pour n'importe quel
    compte). Pas de resolution MusicBrainz/pochette ici - reste volontairement
    brut/rapide, voir routers/artists.py pour les actions a la demande
    (lire/aller a l'artiste) qui font le travail plus lourd au clic."""
    similar_users = get_similar_users(username)[:SIMILAR_USERS_LIMIT]
    if not similar_users:
        return []

    entries = []
    for su in similar_users:
        other = su.get("user_name")
        if not other:
            continue
        for listen in get_user_recent_listens(other, count=per_user_count):
            meta = listen.get("track_metadata") or {}
            title = meta.get("track_name")
            artist = meta.get("artist_name")
            if not title or not artist:
                continue
            mapping = meta.get("mbid_mapping") or {}
            cover_url = None
            if mapping.get("caa_id") and mapping.get("caa_release_mbid"):
                cover_url = f"https://coverartarchive.org/release/{mapping['caa_release_mbid']}/{mapping['caa_id']}-250.jpg"
            entries.append(
                {
                    "title": title,
                    "artist": artist,
                    "album": meta.get("release_name"),
                    "cover_url": cover_url,
                    "listened_by": other,
                    "listened_at": listen.get("listened_at"),
                }
            )

    entries.sort(key=lambda e: e["listened_at"] or 0, reverse=True)
    return entries[:limit]
