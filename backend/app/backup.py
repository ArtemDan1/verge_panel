import os
import re
import subprocess
import tempfile
from pathlib import Path
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse

from app.config import settings
from app.db import engine, get_db
from app.deps import get_current_admin, get_reloader
from app.reloader import Reloader
from app.runtime import restore_lock
from app.bootstrap import sync_admin
from app.services import apply_proxy, sync_warp_domains


def libpq_url(database_url: str) -> str:
    # postgresql+psycopg://...  ->  postgresql://...
    return re.sub(r"^(postgresql)\+[a-z0-9]+://", r"\1://", database_url)


router = APIRouter(tags=["backup"], dependencies=[Depends(get_current_admin)])


@router.get("/backup/export")
def export_db():
    url = libpq_url(settings.database_url)
    proc = subprocess.Popen(["pg_dump", "-Fc", url], stdout=subprocess.PIPE)

    def _stream():
        try:
            for chunk in iter(lambda: proc.stdout.read(65536), b""):
                yield chunk
        finally:
            proc.wait()

    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return StreamingResponse(
        _stream(),
        media_type="application/octet-stream",
        headers={"content-disposition": f'attachment; filename="naive-backup-{ts}.dump"'},
    )


@router.post("/backup/import")
def import_db(
    dump: UploadFile = File(...),
    confirm: str = Form(""),
    db=Depends(get_db),
    reloader: Reloader = Depends(get_reloader),
):
    if confirm != "true":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "confirm=true required")
    url = libpq_url(settings.database_url)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".dump")
    # Pause background loops and release every app-held DB connection first:
    # pg_restore --clean issues DROP/CREATE which deadlocks against any open
    # transaction the app holds (including this request's own session).
    restore_lock.set()
    try:
        tmp.write(dump.file.read())
        tmp.flush()
        tmp.close()
        db.close()
        engine.dispose()
        try:
            result = subprocess.run(
                ["pg_restore", "--clean", "--if-exists", "--no-owner", "-d", url, tmp.name],
                capture_output=True,
                timeout=300,
            )
        except subprocess.TimeoutExpired:
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR,
                                "pg_restore timed out")
        if result.returncode != 0:
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR,
                                result.stderr.decode("utf-8", "replace")[:500])
        # A dump from an older release restores its old schema + alembic
        # version; bring it up to this release's schema right away.
        mig = subprocess.run(
            ["alembic", "-x", "restore_backup=true", "upgrade", "head"],
            cwd=Path(__file__).resolve().parent.parent,
            capture_output=True,
            timeout=120,
        )
        if mig.returncode != 0:
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR,
                                "migrate after restore failed: "
                                + mig.stderr.decode("utf-8", "replace")[:500])
    finally:
        os.unlink(tmp.name)
        restore_lock.clear()
    # The dump carries the old server's admins; env stays authoritative.
    sync_admin(db)
    sync_warp_domains(db)
    apply_proxy(db, reloader)
    return {"status": "restored"}
