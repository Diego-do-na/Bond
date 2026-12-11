"""Upload statement files and start an asynchronous analysis.

Request examples::

    POST /runs
    Content-Type: multipart/form-data
    files[]: statement.csv
    name: Ana López
    email: ana@example.mx
    last4: 1234

    POST /runs
    Content-Type: application/json
    {"demo": true}

Both requests return ``202 {"run_id": "..."}``. Files are staged in a
run-specific temporary directory and removed after analysis finishes.
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import JSONResponse
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException

from bond.actions.cancel_email import UserProfile
from bond.agents.runs import execute_run
from bond.api.errors import error_body
from bond.core import storage

router = APIRouter()

_MAX_FILES = 12
_MAX_FILE_SIZE = 10 * 1024 * 1024
_CHUNK_SIZE = 64 * 1024
_SYNTHETIC_DIR = Path(__file__).resolve().parents[3] / "data" / "synthetic"


def _validation_error(message: str) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=error_body("validation_error", message),
    )


async def _execute_and_remove(
    run_id: str,
    file_paths: list[Path],
    user: UserProfile,
    temp_dir: Path,
) -> None:
    try:
        await execute_run(run_id, file_paths, user)
    finally:
        shutil.rmtree(temp_dir)


async def _copy_upload(upload: UploadFile, destination: Path) -> bool:
    size = 0
    with destination.open("wb") as target:
        while chunk := await upload.read(_CHUNK_SIZE):
            size += len(chunk)
            if size > _MAX_FILE_SIZE:
                return False
            target.write(chunk)
    return True


@router.post("/runs", status_code=202)
async def create_run(request: Request, background_tasks: BackgroundTasks) -> JSONResponse:
    """Validate uploaded statements (or demo data) and queue a run."""
    content_type = request.headers.get("content-type", "").lower()
    run_id = uuid4().hex
    temp_dir: Path | None = None
    form = None
    scheduled = False

    try:
        name = ""
        email = ""
        last4: str | None = None
        if content_type.startswith("application/json"):
            try:
                payload = await request.json()
            except ValueError:
                return _validation_error("El cuerpo JSON no es válido.")
            if not isinstance(payload, dict) or payload.get("demo") is not True:
                return _validation_error("La solicitud JSON debe incluir demo: true.")
            demo_files = sorted(_SYNTHETIC_DIR.glob("*.csv"))
            if not demo_files:
                return _validation_error("No hay archivos de ejemplo disponibles.")
        elif content_type.startswith("multipart/form-data"):
            try:
                form = await request.form(max_files=_MAX_FILES + 1, max_fields=3)
            except MultiPartException:
                return _validation_error("Adjunta de 1 a 12 archivos y solo los campos permitidos.")
            name = str(form.get("name") or "")
            email = str(form.get("email") or "")
            last4_value = form.get("last4")
            last4 = str(last4_value) if last4_value else None
            uploads = [
                value
                for field in ("files[]", "files")
                for value in form.getlist(field)
                if isinstance(value, UploadFile)
            ]
            if not 1 <= len(uploads) <= _MAX_FILES:
                return _validation_error("Adjunta de 1 a 12 archivos.")
            for upload in uploads:
                suffix = Path(upload.filename or "").suffix.lower()
                if suffix not in {".csv", ".pdf"}:
                    return _validation_error("Solo se aceptan archivos .csv o .pdf.")
        else:
            return _validation_error("Envía archivos multipart o solicita demo: true.")

        temp_dir = Path(tempfile.mkdtemp(prefix=f"bond-run-{run_id}-"))
        file_paths: list[Path] = []
        if content_type.startswith("application/json"):
            for index, source in enumerate(demo_files, start=1):
                destination = temp_dir / f"file-{index:02d}.csv"
                shutil.copyfile(source, destination)
                file_paths.append(destination)
        else:
            for index, upload in enumerate(uploads, start=1):
                destination = temp_dir / f"file-{index:02d}{Path(upload.filename or '').suffix.lower()}"
                if not await _copy_upload(upload, destination):
                    return _validation_error("Cada archivo debe pesar 10 MB o menos.")
                file_paths.append(destination)
        storage.save_run(run_id, status="queued")
        background_tasks.add_task(
            _execute_and_remove,
            run_id,
            file_paths,
            UserProfile(name=name, email=email, last4=last4),
            temp_dir,
        )
        scheduled = True
        return JSONResponse(status_code=202, content={"run_id": run_id})
    finally:
        if form is not None:
            await form.close()
        if temp_dir is not None and not scheduled:
            shutil.rmtree(temp_dir, ignore_errors=True)
