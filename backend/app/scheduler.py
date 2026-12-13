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


def run_once() -> None:
    db = SessionLocal()
    try:
        publish_due(db)
        sync_due(db)
        STATUS["last_tick"] = datetime.now(timezone.utc)
        STATUS["ticks"] += 1
    except Exception as exc:
        logger.exception("scheduler tick failed")
        STATUS["last_error"], STATUS["last_error_at"] = str(exc)[:500], datetime.now(timezone.utc)
        db.rollback()
    finally:
        db.close()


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
