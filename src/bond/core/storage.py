"""Persistencia local de Bond con SQLAlchemy (SPEC 5.1).

Mapa tabla → modelo Pydantic (la columna `json` guarda `model_dump_json()` y se
lee con `model_validate_json()`):

| Tabla          | Fila ORM       | Modelo Pydantic | Llave primaria    |
|----------------|----------------|-----------------|-------------------|
| `runs`         | Run            | (ninguno)       | id                |
| `transactions` | TransactionRow | Transaction     | (run_id, id)      |
| `leaks`        | LeakRow        | Leak            | (run_id, id)      |
| `actions`      | ActionRow      | Action          | id                |
| `app_specs`    | AppSpecRow     | MiniAppSpec     | (id, version)     |
| `events`       | EventRow       | AgentEvent      | id (autoincrement)|

Las tablas v2 (`leak_state`, `conversation`, `widget`, …) viven en
`bond.product.tables` sobre esta misma `Base`; `init_db` las importa antes de
`create_all`.

Privacidad: las columnas sueltas solo llevan ids, estados, fechas y versiones;
descripciones y comercios viven dentro de `json`, que no se indexa. Quien llama
debe guardar únicamente transacciones ya tachadas.

La base sale de `BOND_DB_URL` la primera vez que se usa; `init_db(url)` la cambia.
Los `Decimal` dentro de dicts libres (`details`, `payload`, `data`, `seed`)
regresan como cadenas.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import JSON, Engine, Text, create_engine, delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from bond.core.config import get_settings
from bond.core.models import Action, AgentEvent, Leak, MiniAppSpec, Transaction


class Base(DeclarativeBase):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    status: Mapped[str] = mapped_column(default="queued")
    period_start: Mapped[date | None]
    period_end: Mapped[date | None]
    privacy_counts: Mapped[dict] = mapped_column(JSON, default=dict)


class TransactionRow(Base):
    __tablename__ = "transactions"

    run_id: Mapped[str] = mapped_column(primary_key=True)
    id: Mapped[str] = mapped_column(primary_key=True)
    position: Mapped[int]
    json: Mapped[str] = mapped_column(Text)


class LeakRow(Base):
    __tablename__ = "leaks"

    run_id: Mapped[str] = mapped_column(primary_key=True)
    id: Mapped[str] = mapped_column(primary_key=True)
    position: Mapped[int]
    json: Mapped[str] = mapped_column(Text)


class ActionRow(Base):
    __tablename__ = "actions"

    id: Mapped[str] = mapped_column(primary_key=True)
    run_id: Mapped[str] = mapped_column(index=True)
    leak_id: Mapped[str]
    status: Mapped[str]
    position: Mapped[int]
    json: Mapped[str] = mapped_column(Text)


class AppSpecRow(Base):
    __tablename__ = "app_specs"

    id: Mapped[str] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[str | None]
    json: Mapped[str] = mapped_column(Text)
    url: Mapped[str | None]


class EventRow(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(index=True)
    ts: Mapped[datetime]
    json: Mapped[str] = mapped_column(Text)


SessionLocal: sessionmaker[Session] = sessionmaker(expire_on_commit=False)
_engine: Engine | None = None


def _create_engine(url: str) -> Engine:
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite":
        return create_engine(url)
    options: dict = {"connect_args": {"check_same_thread": False}}
    if parsed.database in (None, "", ":memory:"):
        # one shared connection, otherwise each thread sees its own empty database
        options["poolclass"] = StaticPool
    return create_engine(url, **options)


def init_db(url: str | None = None) -> Engine:
    """Crea las tablas que falten y liga `SessionLocal`.

    Sin `url` reutiliza el engine actual o usa `BOND_DB_URL`. Con `url` abre un
    engine nuevo y descarta el anterior.
    """
    global _engine
    # v2 tables live in bond.product.tables on this same Base; importing here
    # (not at module top) avoids the import cycle and registers them before create_all.
    import bond.product.tables  # noqa: F401

    if url is not None or _engine is None:
        engine = _create_engine(url or get_settings().bond_db_url)
        Base.metadata.create_all(engine)
        if _engine is not None:
            _engine.dispose()
        _engine = engine
        SessionLocal.configure(bind=engine)
    else:
        Base.metadata.create_all(_engine)
    return _engine


def _transaction():
    """Session in a transaction that commits on exit and rolls back on error."""
    if _engine is None:
        init_db()
    return SessionLocal.begin()


# --- runs -------------------------------------------------------------------


def save_run(
    run_id: str,
    *,
    status: str | None = None,
    period_start: date | None = None,
    period_end: date | None = None,
    privacy_counts: dict | None = None,
) -> Run:
    """Crea o actualiza un run; los argumentos en `None` no cambian lo guardado."""
    changes = {
        "status": status,
        "period_start": period_start,
        "period_end": period_end,
        "privacy_counts": privacy_counts,
    }
    with _transaction() as session:
        run = session.get(Run, run_id)
        if run is None:
            run = Run(id=run_id)
            session.add(run)
        for name, value in changes.items():
            if value is not None:
                setattr(run, name, value)
    return run


def load_run(run_id: str) -> Run | None:
    with _transaction() as session:
        return session.get(Run, run_id)


# --- transactions and leaks -------------------------------------------------


def _replace_rows(row_type: type[TransactionRow] | type[LeakRow], run_id: str, items: list) -> None:
    unique = {item.id: item for item in items}
    with _transaction() as session:
        session.execute(delete(row_type).where(row_type.run_id == run_id))
        session.add_all(
            row_type(run_id=run_id, id=item.id, position=position, json=item.model_dump_json())
            for position, item in enumerate(unique.values())
        )


def _load_rows(row_type: type[TransactionRow] | type[LeakRow], run_id: str) -> list[str]:
    query = select(row_type.json).where(row_type.run_id == run_id).order_by(row_type.position)
    with _transaction() as session:
        return list(session.scalars(query))


def save_transactions(run_id: str, transactions: list[Transaction]) -> None:
    """Reemplaza las transacciones del run (ya tachadas); ids repetidos se unen."""
    _replace_rows(TransactionRow, run_id, transactions)


def load_transactions(run_id: str) -> list[Transaction]:
    return [Transaction.model_validate_json(raw) for raw in _load_rows(TransactionRow, run_id)]


def save_leaks(run_id: str, leaks: list[Leak]) -> None:
    """Reemplaza las fugas del run, conservando el orden de la lista."""
    _replace_rows(LeakRow, run_id, leaks)


def load_leaks(run_id: str) -> list[Leak]:
    return [Leak.model_validate_json(raw) for raw in _load_rows(LeakRow, run_id)]


# --- actions ----------------------------------------------------------------


def _fill_action(row: ActionRow, action: Action) -> None:
    row.leak_id = action.leak_id
    row.status = action.status
    row.json = action.model_dump_json()


def save_action(run_id: str, action: Action) -> None:
    """Inserta o reemplaza una acción. `action.id` debe ser único entre runs."""
    with _transaction() as session:
        row = session.get(ActionRow, action.id)
        if row is None:
            query = select(ActionRow.position).where(ActionRow.run_id == run_id)
            position = max(session.scalars(query), default=-1) + 1
            row = ActionRow(id=action.id, run_id=run_id, position=position)
            session.add(row)
        elif row.run_id != run_id:
            raise ValueError(f"action id {action.id!r} already belongs to another run")
        _fill_action(row, action)


def update_action(action: Action) -> None:
    """Actualiza una acción existente; `KeyError` si no se ha guardado."""
    with _transaction() as session:
        row = session.get(ActionRow, action.id)
        if row is None:
            raise KeyError(action.id)
        _fill_action(row, action)


def load_action(action_id: str) -> Action | None:
    with _transaction() as session:
        row = session.get(ActionRow, action_id)
        return None if row is None else Action.model_validate_json(row.json)


def load_actions(run_id: str) -> list[Action]:
    query = select(ActionRow.json).where(ActionRow.run_id == run_id).order_by(ActionRow.position)
    with _transaction() as session:
        return [Action.model_validate_json(raw) for raw in session.scalars(query)]


# --- app specs --------------------------------------------------------------


def _spec_row(session: Session, spec_id: str, version: int | None = None) -> AppSpecRow | None:
    query = select(AppSpecRow).where(AppSpecRow.id == spec_id)
    if version is not None:
        query = query.where(AppSpecRow.version == version)
    return session.scalars(query.order_by(AppSpecRow.version.desc()).limit(1)).first()


def save_spec(spec: MiniAppSpec, *, run_id: str | None = None, url: str | None = None) -> None:
    """Guarda una versión de la spec.

    Sin `run_id` o `url`, se conservan los de esa versión o, si es nueva, los de
    la versión más reciente.
    """
    with _transaction() as session:
        row = _spec_row(session, spec.id, spec.version)
        previous = row or _spec_row(session, spec.id)
        if previous is not None:
            run_id = run_id if run_id is not None else previous.run_id
            url = url if url is not None else previous.url
        if row is None:
            row = AppSpecRow(id=spec.id, version=spec.version)
            session.add(row)
        row.run_id = run_id
        row.url = url
        row.json = spec.model_dump_json()


def load_spec(spec_id: str, version: int | None = None) -> MiniAppSpec | None:
    """La versión pedida o, sin `version`, la más reciente."""
    with _transaction() as session:
        row = _spec_row(session, spec_id, version)
        return None if row is None else MiniAppSpec.model_validate_json(row.json)


def load_spec_url(spec_id: str) -> str | None:
    """URL publicada de la versión más reciente, o `None`."""
    with _transaction() as session:
        row = _spec_row(session, spec_id)
        return None if row is None else row.url


# --- events -----------------------------------------------------------------


def append_event(event: AgentEvent) -> None:
    with _transaction() as session:
        session.add(EventRow(run_id=event.run_id, ts=event.ts, json=event.model_dump_json()))


def load_events(run_id: str) -> list[AgentEvent]:
    """Eventos del run en el orden en que se agregaron."""
    query = select(EventRow.json).where(EventRow.run_id == run_id).order_by(EventRow.id)
    with _transaction() as session:
        return [AgentEvent.model_validate_json(raw) for raw in session.scalars(query)]
