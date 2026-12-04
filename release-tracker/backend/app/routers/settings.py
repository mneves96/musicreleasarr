import secrets

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from .. import scheduler
from ..models import NavidromeUserMapping
from ..schemas import (
    LastfmAuthFinishIn,
    LastfmAuthStartOut,
    NavidromeUserMappingOut,
    NavidromeUserMappingUpdateIn,
    SettingsOut,
    SettingsUpdateIn,
    TestConnectionResult,
)
from ..services import lastfm, navidrome, notify

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=SettingsOut)
def read_settings(db: Session = Depends(get_db)):
    settings = scheduler.get_settings(db)
    if not settings.calendar_token:
        settings.calendar_token = secrets.token_urlsafe(24)
        db.commit()
        db.refresh(settings)
    return settings


@router.post("/regenerate-calendar-token", response_model=SettingsOut)
def regenerate_calendar_token(db: Session = Depends(get_db)):
    settings = scheduler.get_settings(db)
    settings.calendar_token = secrets.token_urlsafe(24)
    db.commit()
    db.refresh(settings)
    return settings


@router.put("", response_model=SettingsOut)
def update_settings(payload: SettingsUpdateIn, db: Session = Depends(get_db)):
    settings = scheduler.get_settings(db)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(settings, key, value)
    db.commit()
    db.refresh(settings)
    scheduler.reschedule()
    return settings


@router.post("/test-metube", response_model=TestConnectionResult)
def test_metube(db: Session = Depends(get_db)):
    settings = scheduler.get_settings(db)
    if not settings.metube_url:
        return TestConnectionResult(ok=False, message="URL MeTube non renseignée")
    try:
        resp = httpx.get(settings.metube_url, timeout=10)
        resp.raise_for_status()
        return TestConnectionResult(ok=True, message="MeTube joignable")
    except Exception as exc:
        return TestConnectionResult(ok=False, message=f"MeTube injoignable : {exc}")


@router.post("/test-navidrome", response_model=TestConnectionResult)
def test_navidrome(db: Session = Depends(get_db)):
    settings = scheduler.get_settings(db)
    if not (settings.navidrome_url and settings.navidrome_username and settings.navidrome_password):
        return TestConnectionResult(ok=False, message="Identifiants Navidrome incomplets")

    ok, message = navidrome.ping(settings.navidrome_url, settings.navidrome_username, settings.navidrome_password)
    return TestConnectionResult(ok=ok, message=message)


@router.get("/navidrome-users", response_model=list[NavidromeUserMappingOut])
def list_navidrome_users(db: Session = Depends(get_db)):
    """Synchronise la table de mapping avec la vraie liste des utilisateurs
    Navidrome (API native, admin requis - voir navidrome.get_users, le
    Subsonic getUsers.view ne renvoie en realite que le compte connecte) et
    la renvoie telle quelle. Une ligne NavidromeUserMapping est creee (sans
    compte ListenBrainz associe) pour tout utilisateur Navidrome encore
    inconnu - jamais supprimee meme si l'utilisateur disparait cote
    Navidrome, pour ne pas perdre une association deja renseignee."""
    settings = scheduler.get_settings(db)
    if not (settings.navidrome_url and settings.navidrome_username and settings.navidrome_password):
        raise HTTPException(422, "Identifiants Navidrome incomplets")

    try:
        users = navidrome.get_users(settings.navidrome_url, settings.navidrome_username, settings.navidrome_password)
    except Exception as exc:
        raise HTTPException(502, f"Impossible de récupérer les utilisateurs Navidrome : {exc}")

    existing = {m.navidrome_username: m for m in db.query(NavidromeUserMapping).all()}
    for user in users:
        username = user.get("userName")
        if username and username not in existing:
            mapping = NavidromeUserMapping(navidrome_username=username)
            db.add(mapping)
            existing[username] = mapping
    db.commit()

    return db.query(NavidromeUserMapping).order_by(NavidromeUserMapping.navidrome_username).all()


@router.put("/navidrome-users/{navidrome_username}", response_model=NavidromeUserMappingOut)
def update_navidrome_user_mapping(navidrome_username: str, payload: NavidromeUserMappingUpdateIn, db: Session = Depends(get_db)):
    mapping = db.query(NavidromeUserMapping).filter(NavidromeUserMapping.navidrome_username == navidrome_username).first()
    if mapping is None:
        mapping = NavidromeUserMapping(navidrome_username=navidrome_username)
        db.add(mapping)
    mapping.listenbrainz_username = payload.listenbrainz_username or None
    db.commit()
    db.refresh(mapping)
    return mapping


@router.post("/test-email", response_model=TestConnectionResult)
def test_email(db: Session = Depends(get_db)):
    settings = scheduler.get_settings(db)
    ok, message = notify.send_email(
        settings, "Test MusicReleasarr", "Ceci est un email de test de MusicReleasarr."
    )
    return TestConnectionResult(ok=ok, message=message)


@router.post("/test-pushbullet", response_model=TestConnectionResult)
def test_pushbullet(db: Session = Depends(get_db)):
    settings = scheduler.get_settings(db)
    ok, message = notify.send_pushbullet(
        settings, "Test MusicReleasarr", "Ceci est une notification de test."
    )
    return TestConnectionResult(ok=ok, message=message)


@router.post("/run-scan", response_model=TestConnectionResult)
def run_scan_now():
    scheduler.run_full_cycle()
    return TestConnectionResult(ok=True, message="Scan exécuté")


def _require_lastfm_credentials(settings) -> None:
    if not settings.lastfm_api_key or not settings.lastfm_api_secret:
        raise HTTPException(422, "Renseigne la clé API et le secret Last.fm avant de te connecter")


@router.post("/lastfm-auth-start", response_model=LastfmAuthStartOut)
def lastfm_auth_start(db: Session = Depends(get_db)):
    """1ere etape du flux de connexion Last.fm (schema "desktop", sans URL de
    callback) : recupere un jeton temporaire et l'URL a ouvrir pour autoriser
    l'app - voir services/lastfm.py pour le detail du flux complet."""
    settings = scheduler.get_settings(db)
    _require_lastfm_credentials(settings)
    try:
        token = lastfm.get_auth_token(settings.lastfm_api_key, settings.lastfm_api_secret)
    except Exception as exc:
        raise HTTPException(502, f"Last.fm indisponible : {exc}") from exc
    return LastfmAuthStartOut(token=token, auth_url=lastfm.auth_url(settings.lastfm_api_key, token))


@router.post("/lastfm-auth-finish", response_model=SettingsOut)
def lastfm_auth_finish(payload: LastfmAuthFinishIn, db: Session = Depends(get_db)):
    """2e etape : une fois l'utilisateur revenu de la page d'autorisation
    Last.fm, echange le jeton contre une cle de session permanente."""
    settings = scheduler.get_settings(db)
    _require_lastfm_credentials(settings)
    try:
        session = lastfm.get_session(settings.lastfm_api_key, settings.lastfm_api_secret, payload.token)
    except Exception as exc:
        raise HTTPException(502, f"Autorisation Last.fm échouée (as-tu bien validé sur last.fm ?) : {exc}") from exc
    settings.lastfm_session_key = session.get("key")
    settings.lastfm_username = session.get("name")
    db.commit()
    db.refresh(settings)
    return settings


@router.post("/lastfm-disconnect", response_model=SettingsOut)
def lastfm_disconnect(db: Session = Depends(get_db)):
    settings = scheduler.get_settings(db)
    settings.lastfm_session_key = None
    settings.lastfm_username = None
    db.commit()
    db.refresh(settings)
    return settings
