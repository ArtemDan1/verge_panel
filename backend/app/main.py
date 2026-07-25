import asyncio
from contextlib import asynccontextmanager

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

    tasks = [asyncio.create_task(_usage_loop()), asyncio.create_task(_maintenance_loop())]
    try:
        yield
    finally:
        for t in tasks:
            t.cancel()


def create_app() -> FastAPI:
    app = FastAPI(title="Verge Panel", lifespan=lifespan)
    from app.routers import auth, clients, settings as settings_router, subscription, warp as warp_router
    from app import backup

    app.include_router(auth.router, prefix="/api")
    app.include_router(clients.router, prefix="/api")
    app.include_router(settings_router.router, prefix="/api")
    app.include_router(backup.router, prefix="/api")
    app.include_router(warp_router.router, prefix="/api")
    app.include_router(subscription.router)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app


app = create_app()
