import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .auth import require_auth
from .db import init_db
from .routers import (
    artists,
    auth,
    calendar,
    github_releases,
    lyrics,
    metube,
    navidrome,
    reddit,
    releases,
    scrobbling,
    search,
    settings,
    tagging,
    wrap,
)
from .scheduler import shutdown_scheduler, start_scheduler

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    start_scheduler()
    yield
    shutdown_scheduler()


app = FastAPI(title="MusicReleasarr", lifespan=lifespan)

# auth.router (login/setup/status) et calendar.router (flux ICS, protege par
# son propre token dans l'URL) restent accessibles sans session - tout le
# reste de l'API exige une session valide.
app.include_router(auth.router)
app.include_router(calendar.router)

protected = [Depends(require_auth)]
app.include_router(search.router, dependencies=protected)
app.include_router(artists.router, dependencies=protected)
app.include_router(releases.router, dependencies=protected)
app.include_router(settings.router, dependencies=protected)
app.include_router(metube.router, dependencies=protected)
app.include_router(tagging.router, dependencies=protected)
app.include_router(navidrome.router, dependencies=protected)
app.include_router(scrobbling.router, dependencies=protected)
app.include_router(reddit.router, dependencies=protected)
app.include_router(github_releases.router, dependencies=protected)
app.include_router(lyrics.router, dependencies=protected)
app.include_router(wrap.router, dependencies=protected)

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")

if os.path.isdir(STATIC_DIR):
    assets_dir = os.path.join(STATIC_DIR, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="static-assets")

    # index.html ne doit jamais etre mis en cache par le navigateur : c'est lui qui
    # reference les fichiers JS/CSS hashes (eux, immuables, peuvent l'etre sans risque).
    # Sans ca, un redeploiement peut sembler "ne rien changer" cote navigateur.
    NO_CACHE_HEADERS = {"Cache-Control": "no-cache, no-store, must-revalidate"}

    # Fallback catch-all pour servir le SPA React (routage cote client avec react-router) :
    # tout chemin qui ne correspond a aucune route API ni fichier statique renvoie index.html.
    @app.get("/{full_path:path}")
    async def spa(full_path: str):
        candidate = os.path.join(STATIC_DIR, full_path)
        if full_path and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(STATIC_DIR, "index.html"), headers=NO_CACHE_HEADERS)
