"""Background loop: publish posts that are due, then pull new stats and messages."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
import threading
import time

from sqlalchemy import text

from .config import get_settings
from .db import SessionLocal, engine
from .services.publisher import publish_due
from .services.sync import sync_due

logger = logging.getLogger("postwell.scheduler")
_stop = threading.Event()
LOCK_ID = 74_8352  # any number; keeps two servers from running the loop at once on Postgres


# Shown on the admin System page.
STATUS: dict = {"last_tick": None, "last_error": "", "last_error_at": None, "ticks": 0}


def _save_status(source: str) -> None:
    """Keep the last run in the database too, so the admin page sees it on serverless hosts."""
    from .models import PlatformSetting

    db = SessionLocal()
    try:
        value = {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in STATUS.items()}
        value["source"] = source
        row = db.get(PlatformSetting, "_job_status")
        if row is None:
            db.add(PlatformSetting(key="_job_status", value=value))
        else:
            row.value = value
        db.commit()
    except Exception:  # pragma: no cover - never let status keeping break a run
        db.rollback()
    finally:
        db.close()


def saved_status() -> dict:
    from .models import PlatformSetting

    db = SessionLocal()
    try:
        row = db.get(PlatformSetting, "_job_status")
        return dict(row.value) if row else {}
    finally:
        db.close()


def run_once(source: str = "background") -> dict:
    db = SessionLocal()
    result = {"published": 0, "synced": 0, "error": ""}
    try:
        result["published"] = publish_due(db) or 0
        result["synced"] = sync_due(db) or 0
        STATUS["last_tick"] = datetime.now(timezone.utc)
        STATUS["ticks"] += 1
    except Exception as exc:
        logger.exception("scheduler tick failed")
        STATUS["last_error"], STATUS["last_error_at"] = str(exc)[:500], datetime.now(timezone.utc)
        result["error"] = str(exc)[:500]
        db.rollback()
    finally:
        db.close()
    _save_status(source)
    return result


def run_locked(source: str) -> dict:
    """Run once, unless another server is already running the jobs (Postgres only)."""
    if engine.dialect.name != "postgresql":
        return run_once(source)
    with engine.connect() as conn:
        if not conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": LOCK_ID + 1}).scalar():
            return {"skipped": "another run is in progress"}
        try:
            return run_once(source)
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": LOCK_ID + 1})


def _loop(interval: int) -> None:
    lock_conn = None
    if engine.dialect.name == "postgresql":
        lock_conn = engine.connect()
    while not _stop.is_set():
        got = True
        if lock_conn is not None:
            got = bool(lock_conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": LOCK_ID}).scalar())
        if got:
            run_once()
        _stop.wait(interval)
    if lock_conn is not None:
        lock_conn.close()


def start() -> threading.Thread:
    t = threading.Thread(target=_loop, args=(get_settings().scheduler_interval_seconds,), daemon=True,
                         name="postwell-scheduler")
    t.start()
    return t


def stop() -> None:
    _stop.set()


def main() -> None:  # python -m app.scheduler (a separate worker process)
    logging.basicConfig(level=logging.INFO)
    from .db import Base
    from . import models  # noqa: F401
    Base.metadata.create_all(engine)
    logger.info("worker started")
    while True:
        run_once()
        time.sleep(get_settings().scheduler_interval_seconds)


if __name__ == "__main__":
    main()
