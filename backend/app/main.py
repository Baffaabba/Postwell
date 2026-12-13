import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import __version__, models  # noqa: F401
from .config import get_settings
from .db import Base, add_missing_columns, engine, get_db
from .models import TrackedLink
from .providers import PROVIDERS, get_provider
from .routers import (accounts, admin, ai, analytics, auth, inbox, keys, mcp, media, playbook, posts, replies, sales,
                      webhooks, workspaces)
from .services import platform, storage
from .services.links import destination_with_utm, record_click

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.environment == "production" and settings.secret_key.startswith("change-me"):
        raise RuntimeError("SECRET_KEY is still the default. Set a long random SECRET_KEY before running in production.")
    # Creates any missing tables. Safe to run on every start.
    Base.metadata.create_all(engine)
    added = add_missing_columns(engine)
    if added:
        logging.getLogger("postwell").info("Added new columns: %s", ", ".join(added))
    # Serverless hosts stop the process between requests, so a timer calls /api/cron/run there instead.
    background_jobs = settings.run_scheduler and not settings.on_vercel
    if background_jobs:
        from . import scheduler
        scheduler.start()
    yield
    if background_jobs:
        from . import scheduler
        scheduler.stop()


app = FastAPI(title="Postwell", version=__version__, lifespan=lifespan,
              description="Open source social media manager: posting, inbox, auto replies, stats and sales.")

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"],
                       allow_headers=["*"])

for r in (auth, workspaces, accounts, media, posts, inbox, replies, ai, analytics, sales, playbook, webhooks, admin, keys,
          mcp):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    return {"ok": True, "version": __version__}


@app.get("/api/config")
def public_config(db: Session = Depends(get_db)):
    p = platform.get_all(db)
    return {
        "app_name": settings.app_name,
        "version": __version__,
        "allow_signup": p["allow_signup"],
        "announcement": p["announcement"],
        "maintenance_mode": p["maintenance_mode"],
        "maintenance_message": p["maintenance_message"],
        "support_email": p["support_email"],
        "mcp_endpoint": f"{settings.base_url}/mcp",
        "direct_upload": storage.direct_upload_enabled(),
        "max_upload_mb": settings.max_upload_mb,
        "public_base_url": settings.base_url,
        "storage": settings.storage_backend,
        "neuro_enabled": bool(settings.neuro_scorer_url),
        "webhooks": {"meta": f"{settings.base_url}/api/webhooks/meta",
                     "paystack": f"{settings.base_url}/api/webhooks/paystack"},
        "oauth_redirects": {k: get_provider(k).redirect_uri for k in PROVIDERS if get_provider(k).auth == "oauth"},
    }


@app.api_route("/api/cron/run", methods=["GET", "POST"], include_in_schema=False)
def cron_run(request: Request):
    """Publish due posts and pull new messages. Called by a timer on hosts without a background process."""
    import hmac

    from . import scheduler

    if not settings.cron_secret:
        raise HTTPException(404, "Not found")
    given = request.headers.get("authorization", "")
    if not hmac.compare_digest(given.encode(), f"Bearer {settings.cron_secret}".encode()):
        raise HTTPException(401, "Wrong cron secret")
    return {"ok": True, **scheduler.run_locked("cron")}


@app.get("/l/{slug}")
def follow_link(slug: str, request: Request, db: Session = Depends(get_db)):
    link = db.scalar(select(TrackedLink).where(TrackedLink.slug == slug))
    if not link:
        raise HTTPException(404, "Link not found")
    record_click(db, link, request.headers.get("referer", ""), request.headers.get("user-agent", ""))
    db.commit()
    return RedirectResponse(destination_with_utm(link), status_code=302)


if settings.storage_backend == "local":
    app.mount("/media", StaticFiles(directory=str(settings.media_path)), name="media")

# The built web app (frontend/dist) is served from the same server when present.
STATIC = Path(__file__).resolve().parent.parent / "static"
if STATIC.is_dir():
    app.mount("/assets", StaticFiles(directory=str(STATIC / "assets")), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        f = STATIC / path
        if path and f.is_file() and STATIC in f.resolve().parents:
            return FileResponse(f)
        return FileResponse(STATIC / "index.html")
