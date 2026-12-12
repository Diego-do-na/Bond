"""Consultor (docs/contratos-v2.md §3.5). The logic lives in `bond.agents.consultant`.

- `POST /v2/ask` (body `AskRequest`) -> `text/event-stream` with events:
  `step` (`AskStep`, 1+), then one `answer` (`Answer`), then `done` (`{}`).
  On failure: `error` (`ErrorBody`) and `done`. A paused Consultor answers
  `error` with code `agent_paused`.
  Before the stream opens: `404 not_found` for an unknown `conversation_id`,
  `422` for an invalid body.
- `GET /v2/conversations`       -> `ConversationList` (most recent first)
- `GET /v2/conversations/{id}`  -> `Conversation` · `404 not_found`
"""
from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse, StreamingResponse

from bond.agents import consultant
from bond.api.errors import error_body
from bond.api.v2 import NOT_IMPLEMENTED
from bond.api.v2.schemas import AskRequest, AskStep, Conversation, ConversationList

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)


def _sse(event: str, data: str) -> str:
    return f"event: {event}\ndata: {data}\n\n"


def _not_found() -> JSONResponse:
    return JSONResponse(status_code=404, content=error_body("not_found", "La conversación no existe."))


@router.post("/ask", responses={200: {"content": {"text/event-stream": {}}}})
async def ask(body: AskRequest):
    if body.conversation_id is not None and not consultant.conversation_exists(body.conversation_id):
        return _not_found()

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[tuple[str, str]] = asyncio.Queue()

    def on_step(step: AskStep) -> None:  # runs in the worker thread
        loop.call_soon_threadsafe(queue.put_nowait, ("step", step.model_dump_json()))

    async def worker() -> None:
        try:
            answer = await asyncio.to_thread(
                consultant.ask, body.question, body.conversation_id, period=body.period, on_step=on_step
            )
            await queue.put(("answer", answer.model_dump_json()))
        except consultant.ConsultorPaused:
            await queue.put(("error", json.dumps(error_body(
                "agent_paused", "El Consultor está en pausa. Reactívalo en Agentes para preguntar."))))
        except consultant.ConversationNotFound:
            await queue.put(("error", json.dumps(error_body("not_found", "La conversación no existe."))))
        except Exception as exc:  # never leak details
            logger.warning("ask: fallo inesperado (%s)", type(exc).__name__)
            await queue.put(("error", json.dumps(error_body(
                "internal_server_error", "No pude responder la pregunta. Intenta de nuevo."))))
        finally:
            await queue.put(("done", "{}"))

    async def stream():
        task = asyncio.create_task(worker())
        try:
            while True:
                event, data = await queue.get()
                yield _sse(event, data)
                if event == "done":
                    break
        finally:
            await task

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/conversations", response_model=ConversationList)
def list_conversations():
    return {"items": consultant.list_conversations()}


@router.get("/conversations/{conversation_id}", response_model=Conversation)
def get_conversation(conversation_id: str):
    conversation = consultant.get_conversation(conversation_id)
    if conversation is None:
        return _not_found()
    return conversation
