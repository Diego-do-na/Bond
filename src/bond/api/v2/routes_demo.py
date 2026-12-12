"""`POST /v2/demo/reset` -> `DemoResetResult`, only with `BOND_DEMO=1` (docs/contratos-v2.md §3.12).

`GET /v2/demo/status` -> `{"enabled": bool}` is the side-effect-free probe the web uses.

Without `BOND_DEMO=1` it answers `403 demo_disabled`. With it, the route runs
`scripts/seed_demo.py`: wipes local state, loads the 2026-06..2026-10 history and
leaves 2026-11.csv in `data/demo_drop/` for the video.
"""
from __future__ import annotations

import importlib.util
import logging
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from bond.api.errors import error_body
from bond.api.v2 import NOT_IMPLEMENTED
from bond.api.v2.schemas import DemoResetResult
from bond.core.config import get_settings

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)
logger = logging.getLogger(__name__)

_SEED_SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "seed_demo.py"


def _load_seed():
    spec = importlib.util.spec_from_file_location("bond_seed_demo", _SEED_SCRIPT)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(_SEED_SCRIPT.name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@router.get("/demo/status")
def demo_status() -> dict[str, bool]:
    """Read-only probe for the web's Presentar button. Never touches local state
    (probing with POST /demo/reset wiped the demo on every page load)."""
    return {"enabled": bool(get_settings().bond_demo)}


@router.post("/demo/reset", response_model=DemoResetResult)
def demo_reset():
    if not get_settings().bond_demo:
        return JSONResponse(
            status_code=403,
            content=error_body("demo_disabled", "El modo demo está apagado. Inicia con BOND_DEMO=1."),
        )
    try:
        seeded = _load_seed().seed()
    except Exception as exc:  # never leak details; the log keeps only the type
        logger.warning("Demo reset failed (%s)", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content=error_body("demo_reset_failed", "No pudimos reiniciar la demo."),
        )
    return DemoResetResult(seeded=seeded)
