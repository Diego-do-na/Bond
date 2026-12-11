"""Leak inbox and state (docs/contratos-v2.md §3.2).

- `GET   /v2/leaks?status=&kind=&sort=` -> `LeakList`
- `GET   /v2/leaks/{leak_id}`           -> `LeakV2`
- `PATCH /v2/leaks/{leak_id}`           -> `LeakV2` (body `LeakPatch`)
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter

from bond.api.v2 import NOT_IMPLEMENTED, not_implemented
from bond.api.v2.schemas import LeakList, LeakPatch, LeakV2
from bond.core.models import LeakKind, LeakStatus

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)


@router.get("/leaks", response_model=LeakList)
def list_leaks(
    status: LeakStatus | None = None,
    kind: LeakKind | None = None,
    sort: Literal["amount", "easy"] = "amount",
):
    return not_implemented()


@router.get("/leaks/{leak_id}", response_model=LeakV2)
def get_leak(leak_id: str):
    return not_implemented()


@router.patch("/leaks/{leak_id}", response_model=LeakV2)
def patch_leak(leak_id: str, body: LeakPatch):
    return not_implemented()
