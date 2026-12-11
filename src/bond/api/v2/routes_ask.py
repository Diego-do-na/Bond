"""Consultor (docs/contratos-v2.md §3.5).

- `POST /v2/ask` (body `AskRequest`) -> `text/event-stream` with events:
  `step` (`AskStep`), then one `answer` (`Answer`), then `done` (`{}`).
  On failure: `error` (`ErrorBody`) and `done`.
- `GET /v2/conversations`       -> `ConversationList`
- `GET /v2/conversations/{id}`  -> `Conversation`
"""
from __future__ import annotations

from fastapi import APIRouter

from bond.api.v2 import NOT_IMPLEMENTED, not_implemented
from bond.api.v2.schemas import AskRequest, Conversation, ConversationList

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)


@router.post("/ask", responses={200: {"content": {"text/event-stream": {}}}})
def ask(body: AskRequest):
    return not_implemented()


@router.get("/conversations", response_model=ConversationList)
def list_conversations():
    return not_implemented()


@router.get("/conversations/{conversation_id}", response_model=Conversation)
def get_conversation(conversation_id: str):
    return not_implemented()
