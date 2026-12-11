"""bond-host storage: the ``host_apps`` registry and each app's materialized tables.

One database (``DATABASE_URL``) holds both:

* ``host_apps(id, version, spec_json, created_at)``: every published version of
  every app; primary key ``(id, version)``. The latest version is the live one.
* the app tables, ``app_{id}_{table}``, created by ``bond.replace.engine``.

``HostDB`` opens the engine lazily, so importing ``host.app`` touches no disk.
SQLite in memory (``sqlite://``) uses one shared connection (tests).
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime

from sqlalchemy import (
    Column,
    DateTime,
    Engine,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    func,
    select,
)
from sqlalchemy.engine import make_url
from sqlalchemy.pool import StaticPool

from bond.core.models import MiniAppSpec
from bond.replace.engine import AppDB, materialize

_metadata = MetaData()
host_apps = Table(
    "host_apps",
    _metadata,
    Column("id", String(100), primary_key=True),
    Column("version", Integer, primary_key=True),
    Column("spec_json", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)


def make_engine(url: str) -> Engine:
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite":
        return create_engine(url, pool_pre_ping=True)
    options: dict = {"connect_args": {"check_same_thread": False}}
    if parsed.database in (None, "", ":memory:"):
        options["poolclass"] = StaticPool  # one shared in-memory database
    return create_engine(url, **options)


class HostDB:
    """Registry of published apps plus a cache of their ``AppDB`` handles."""

    def __init__(self, url: str) -> None:
        self.url = url
        self._engine: Engine | None = None
        self._appdbs: dict[tuple[str, int], AppDB] = {}
        self._lock = threading.Lock()

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            with self._lock:
                if self._engine is None:
                    engine = make_engine(self.url)
                    _metadata.create_all(engine)
                    self._engine = engine
        return self._engine

    def latest(self, app_id: str) -> MiniAppSpec | None:
        """The live (latest) spec of ``app_id``, or ``None``."""
        query = (select(host_apps.c.spec_json).where(host_apps.c.id == app_id)
                 .order_by(host_apps.c.version.desc()).limit(1))
        with self.engine.connect() as conn:
            raw = conn.execute(query).scalar()
        return None if raw is None else MiniAppSpec.model_validate_json(raw)

    def latest_version(self, app_id: str) -> int | None:
        query = select(func.max(host_apps.c.version)).where(host_apps.c.id == app_id)
        with self.engine.connect() as conn:
            return conn.execute(query).scalar()

    def save(self, spec: MiniAppSpec) -> None:
        """Store ``spec`` as version ``spec.version`` of ``spec.id`` (replacing that version)."""
        with self.engine.begin() as conn:
            conn.execute(host_apps.delete().where(
                (host_apps.c.id == spec.id) & (host_apps.c.version == spec.version)))
            conn.execute(host_apps.insert().values(
                id=spec.id, version=spec.version, spec_json=spec.model_dump_json(),
                created_at=datetime.now(UTC)))

    def appdb(self, spec: MiniAppSpec) -> AppDB:
        """Materialize ``spec`` (idempotent, additive) and return its handle, cached per version."""
        key = (spec.id, spec.version)
        with self._lock:
            cached = self._appdbs.get(key)
            if cached is not None and cached.spec == spec:
                return cached
        appdb = materialize(spec, self.engine)
        with self._lock:
            self._appdbs[key] = appdb
        return appdb

    def dispose(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None
        self._appdbs.clear()
