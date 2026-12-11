"""FastAPI application factory for Bond."""
from __future__ import annotations

import importlib
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from bond.api.errors import (
    http_exception_handler,
    internal_exception_handler,
    validation_exception_handler,
)
from bond.core.config import get_settings
from bond.core import ollama, storage

logger = logging.getLogger(__name__)
_ROUTERS = ("routes_upload", "routes_runs", "routes_report", "routes_actions", "routes_apps")


def create_app() -> FastAPI:
    """Create the Bond API application and attach available route modules."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        storage.init_db()
        yield

    app = FastAPI(title="Bond API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, internal_exception_handler)

    @app.get("/health")
    def health() -> dict[str, str | bool]:
        return {
            "status": "ok",
            "mode": get_settings().llm_mode,
            "ollama": ollama.is_available(),
        }

    for module_name in _ROUTERS:
        try:
            module = importlib.import_module(f"bond.api.{module_name}")
        except ImportError:
            logger.warning("API router is unavailable: bond.api.%s", module_name)
            continue
        app.include_router(module.router)

    # v2 routers carry their own "/v2" prefix (docs/contratos-v2.md)
    from bond.api.v2 import ROUTER_MODULES as v2_routers

    for module_name in v2_routers:
        try:
            module = importlib.import_module(f"bond.api.v2.{module_name}")
        except ImportError:
            logger.warning("API router is unavailable: bond.api.v2.%s", module_name)
            continue
        app.include_router(module.router)

    return app
