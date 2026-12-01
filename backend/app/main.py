import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from time import monotonic

from fastapi import FastAPI

from app.config import settings


async def _usage_loop():
    from app.db import SessionLocal
    from app.runtime import restore_lock
    from app.usage import LogTailer, parse_log_line, apply_usage

    tailer = LogTailer(settings.traffic_log_path, settings.usage_state_path)
    while True:
        try:
            if restore_lock.is_set():
                await asyncio.sleep(5)
                continue
            lines = tailer.read_new()
            if lines:
                db = SessionLocal()
                try:
                    records = [r for line in lines if (r := parse_log_line(line))]
                    apply_usage(db, records)
                finally:
                    db.close()
        except Exception:
            pass
        await asyncio.sleep(5)


async def _maintenance_loop():
    from app.db import SessionLocal
    from app.reloader import AdminApiReloader
    from app.runtime import restore_lock
    from app.scheduler import run_maintenance

    while True:
        try:
            if restore_lock.is_set():
                await asyncio.sleep(60)
                continue
            db = SessionLocal()
            try:
                run_maintenance(db, AdminApiReloader())
            finally:
                db.close()
        except Exception:
            pass
        await asyncio.sleep(60)


def _check_relays(check_caa: bool):
    from app.caa import check_all_caa
    from app.db import SessionLocal
    from app.relays import check_all
    from app.reloader import AdminApiReloader

    with SessionLocal() as db:
        check_all(db, AdminApiReloader(), datetime.now(timezone.utc))
    if check_caa:
        with SessionLocal() as db:
            check_all_caa(db)


async def _relay_loop():
    from app.runtime import restore_lock

    next_caa_check = 0.0

    while True:
        if not restore_lock.is_set():
            try:
                check_caa = monotonic() >= next_caa_check
                await asyncio.to_thread(_check_relays, check_caa)
                if check_caa:
                    next_caa_check = monotonic() + 600
            except Exception:
                logging.getLogger(__name__).exception("Relay checks failed")
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.db import SessionLocal
    from app.bootstrap import run
    from app.reloader import AdminApiReloader

    db = SessionLocal()
    try:
        run(db, AdminApiReloader())
    finally:
        db.close()

    tasks = [
        asyncio.create_task(_usage_loop()),
        asyncio.create_task(_maintenance_loop()),
        asyncio.create_task(_relay_loop()),
    ]
    try:
        yield
    finally:
        for t in tasks:
            t.cancel()


def create_app() -> FastAPI:
    app = FastAPI(title="Verge Panel", lifespan=lifespan)
    from app.routers import auth, clients, install, relays, subscription, warp as warp_router
    from app import backup

    app.include_router(auth.router, prefix="/api")
    app.include_router(clients.router, prefix="/api")
    app.include_router(backup.router, prefix="/api")
    app.include_router(warp_router.router, prefix="/api")
    app.include_router(subscription.router)
    app.include_router(install.router)
    app.include_router(relays.router, prefix="/api")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app


app = create_app()
