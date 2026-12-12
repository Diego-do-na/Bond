"""Privacy (docs/contratos-v2.md §3.10).

- `GET    /v2/privacy/summary`        -> `PrivacySummary`
- `GET    /v2/privacy/outbound`       -> `OutboundList` (`limit`)
- `POST   /v2/privacy/airplane`       -> `AirplaneState` (body `AirplaneRequest`)
- `DELETE /v2/data?confirm=BORRAR`    -> `DataDeleted`

`GET /privacy/summary` adds two keys beyond `PrivacySummary`: `llm_used` and
`pii_leaked` (previews in the outbound log that fail `privacy.verify`; the UI
shows "datos personales que salieron: 0" from it).
"""
from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from sqlalchemy import delete, func, select

from bond.api.errors import error_body
from bond.api.v2 import NOT_IMPLEMENTED
from bond.api.v2.schemas import (
    AirplaneRequest,
    AirplaneState,
    DataDeleted,
    OutboundList,
    PrivacySummary,
)
from bond.core import storage
from bond.core.config import get_settings
from bond.privacy import outbound, verify
from bond.privacy.audit import AuditLog
from bond.privacy.regex_redact import redact

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)

_TOKEN_GROUPS = {
    "names": ("[NOMBRE]", "[DIRECCION]"),
    "clabes": ("[CLABE]", "[CUENTA]", "[IBAN]"),
    "cards": ("[TARJETA]",),
    "emails": ("[EMAIL]",),
    "phones": ("[TEL]",),
    "rfcs": ("[RFC]", "[CURP]"),
}
# Synthetic lines shown as before/after examples; no real data.
_SAMPLE_LINES = (
    "SPEI A CLABE 012180001234567897 PAGO RENTA",
    "COMPRA TARJETA 4111 1111 1111 1111 TIENDA",  # check-secrets: allow (public test card)
    "CARGO CORREO maria.demo@example.com TEL 5512345678",
)
_PROCESSED_DIRS = ("procesados", "procesadas", "processed")


def _sample() -> list[dict]:
    pairs = []
    for line in _SAMPLE_LINES:
        after, _ = redact(line)
        pairs.append({"before": _mask_line(line), "after": after})
    return pairs


def _mask_line(line: str) -> str:
    """Digits and '@' addresses partially hidden: safe to show next to `after`."""
    out = []
    for word in line.split(" "):
        if "@" in word:
            local, _, domain = word.partition("@")
            out.append(local[:1] + "•••@" + domain)
        elif sum(ch.isdigit() for ch in word) >= 6:
            out.append("•" * (len(word) - 4) + word[-4:])
        else:
            out.append(word)
    return " ".join(out)


def _mode() -> str:
    return "dry" if outbound.is_airplane() or get_settings().llm_mode == "dry" else "live"


@router.get("/privacy/summary", response_model=PrivacySummary)
def privacy_summary():
    from bond.core import ollama
    from bond.core.storage import Run, TransactionRow

    totals: dict[str, int] = {}
    llm_used = False
    for entry in AuditLog.get().to_dict().values():
        llm_used = llm_used or entry["llm_used"]
        for token, count in entry["counts"].items():
            totals[token] = totals.get(token, 0) + count
    redacted = {group: sum(totals.get(t, 0) for t in tokens) for group, tokens in _TOKEN_GROUPS.items()}

    with storage._transaction() as session:
        stored_runs = session.scalar(select(func.count()).select_from(Run)) or 0
        stored_tx = session.scalar(select(func.count()).select_from(TransactionRow)) or 0
    out = outbound.summary()
    settings = get_settings()
    body = {
        "mode": _mode(),
        "airplane": outbound.is_airplane(),
        "local_model": settings.ollama_model,
        "local_model_available": ollama.is_available(),
        "redacted": redacted,
        "redacted_total": sum(totals.values()),
        "outbound_count": out["outbound_count"],
        "outbound_chars": out["outbound_chars"],
        "last_outbound_at": out["last_outbound_at"],
        "stored_runs": stored_runs,
        "stored_transactions": stored_tx,
        "sample": _sample(),
    }
    validated = PrivacySummary.model_validate(body).model_dump(mode="json")
    validated["llm_used"] = llm_used
    validated["pii_leaked"] = out["pii_leaked"]
    return JSONResponse(validated)


@router.get("/privacy/outbound", response_model=OutboundList)
def privacy_outbound(limit: int = Query(100, ge=1, le=1000)):
    return OutboundList.model_validate({"items": outbound.entries(limit)})


@router.post("/privacy/airplane", response_model=AirplaneState)
def set_airplane(body: AirplaneRequest):
    on = outbound.set_airplane(body.enabled)
    return AirplaneState(airplane=on, mode=_mode())


def _clear_dir(path: Path, *, keep_root: bool = True) -> int:
    if not path.is_dir():
        return 0
    count = sum(1 for p in path.rglob("*") if p.is_file())
    for child in path.iterdir():
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    if not keep_root:
        path.rmdir()
    return count


@router.delete("/data", response_model=DataDeleted)
def delete_all_data(confirm: str | None = None):
    if confirm != "BORRAR":
        return JSONResponse(
            status_code=400,
            content=error_body("confirm_required", "Para borrar todo, confirma con confirm=BORRAR."),
        )
    airplane = outbound.is_airplane()
    deleted: dict[str, int] = {}
    storage.init_db()
    with storage._transaction() as session:
        for table in reversed(storage.Base.metadata.sorted_tables):
            deleted[table.name] = session.execute(delete(table)).rowcount or 0
    AuditLog.get().clear()
    from bond.actions.sender import OUTBOX_DIR

    deleted["outbox"] = _clear_dir(OUTBOX_DIR)
    watch = Path(get_settings().bond_watch_dir)
    deleted["bandeja_procesada"] = sum(_clear_dir(watch / name) for name in _PROCESSED_DIRS)
    outbound.reset_airplane_cache()
    outbound.set_airplane(airplane, persist=False)  # in memory only: the table stays empty
    return DataDeleted(deleted=deleted)
