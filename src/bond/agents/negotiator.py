"""Negotiator: specialist agent that decides and drafts the action for a leak.

Rule: **el LLM no decide el kind**. The action kind (``cancel_email``,
``claim_email``, ``replace_with_miniapp``, or ``ignore``) is ALWAYS determined
by :func:`bond.agents.policy.decide` using deterministic rules. In ``live``
mode the negotiator may call the LLM (``tier="light"``) only to polish the
tone of a drafted email in es-MX; the model is never asked for, and cannot
override, ``decision.kind``.

``Negotiator(bus, run_id)`` is an :class:`bond.agents.base.Agent` named
``"negotiator"`` with three tools registered in this module by
:func:`build_tools`:

* ``lookup_cancel_steps(merchant)`` -> :func:`bond.actions.steps.lookup`
* ``draft_cancel_email(leak_id)`` -> :func:`bond.actions.cancel_email.build_cancel`
* ``draft_claim_email(leak_id)`` -> :func:`bond.actions.claim_email.build_claim`

Input::

    {
        "leak": Leak | dict,
        "feasibility": Feasibility | dict | None,  # optional
        "user": UserProfile | dict | None,         # optional
        "app_spec_id": str | None,                 # optional, for replace_with_miniapp
    }

Flow:
1. Run :func:`bond.agents.policy.decide` on ``(leak, feasibility)``.
2. Depending on ``decision.kind``:
   - ``cancel_email``: runs ``lookup_cancel_steps`` and ``draft_cancel_email``.
   - ``claim_email``: runs ``draft_claim_email``.
   - ``replace_with_miniapp``: builds ``{"app_spec_id": ...}`` payload (no email).
   - ``ignore``: builds empty payload (no email).
3. In ``live`` mode, for email actions only, optionally polishes ``subject``
   and ``body_text`` with ``llm.complete(..., tier="light")`` using masked
   placeholders so no user PII is sent to the cloud. Falls back to the
   template draft on any error.
4. Persists ``Action(status="proposed", rationale=decision.rationale_es, ...)``
   via :func:`bond.core.storage.save_action` and emits the ``decision`` event
   with the chosen kind and rationale.
"""

from __future__ import annotations

import asyncio
import hashlib
import html
from dataclasses import dataclass
from typing import Any

from bond.actions.cancel_email import UserProfile, build_cancel
from bond.actions.claim_email import build_claim
from bond.actions.steps import lookup as lookup_steps
from bond.actions.templates import LAST4_PLACEHOLDER, NAME_PLACEHOLDER
from bond.agents import narrate, policy
from bond.agents.base import Agent, AgentError, DryStep
from bond.agents.tools import Tool, ToolRegistry
from bond.core import llm, storage
from bond.core.events import EventBus
from bond.core.models import Action, ActionKind, Leak

__all__ = ["SYSTEM_PROMPT_ES", "Negotiator", "build_tools"]

SYSTEM_PROMPT_ES = """\
Eres el negociador de Bond. Tu tarea es pulir el tono de un borrador de correo
formal en español de México (cancelación de suscripción o reclamo bancario)
para que sea claro, cortés y firme.

Reglas estrictas:
- No cambies montos, fechas, referencias ni nombres de comercios.
- Conserva intactos todos los marcadores entre corchetes como [TU NOMBRE],
  [ÚLTIMOS 4 DÍGITOS] y [CORREO].
- No inventes datos personales ni decidas cambiar el tipo de acción.
- Devuelve únicamente JSON con las claves "subject" y "body_text".
"""

_EMAIL_PLACEHOLDER = "[CORREO]"

_POLISH_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "subject": {"type": "string"},
        "body_text": {"type": "string"},
    },
    "required": ["subject", "body_text"],
    "additionalProperties": False,
}

_KIND_LABELS_ES: dict[ActionKind, str] = {
    ActionKind.cancel_email: "cancelar por correo",
    ActionKind.claim_email: "reclamar cargo",
    ActionKind.replace_with_miniapp: "reemplazar por mini-app",
    ActionKind.ignore: "ignorar",
}


@dataclass(frozen=True)
class _FeasibilityAdapter:
    """Duck-typed view over a Feasibility model or dict."""

    replaceable: bool
    confidence: float
    family: str | None = None
    reason_es: str = ""


class Negotiator(Agent):
    """See the module docstring."""

    tier: str = "light"

    def __init__(self, bus: EventBus, run_id: str) -> None:
        self._all_tools = build_tools(self)
        super().__init__("negotiator", SYSTEM_PROMPT_ES, self._all_tools, bus, run_id)
        self._reset({})

    async def run(self, input: dict) -> dict:
        self._reset(input)
        return await super().run(input)

    # --- state for one run ---------------------------------------------------

    def _reset(self, input: dict) -> None:
        self._input = input
        self._leak: Leak | None = (
            Leak.model_validate(input["leak"]) if "leak" in input and input["leak"] is not None else None
        )
        self._feasibility: _FeasibilityAdapter | None = _parse_feasibility(input.get("feasibility"))
        self._user: UserProfile = _parse_user(input.get("user"))
        raw_spec_id = input.get("app_spec_id") or input.get("spec_id")
        self._app_spec_id: str | None = str(raw_spec_id) if raw_spec_id else None
        self._decision: policy.Decision | None = None
        self._draft: dict[str, Any] | None = None
        self._steps: dict[str, Any] | None = None
        self._action: Action | None = None

    def _require_leak(self) -> Leak:
        if self._leak is None:
            raise ValueError("falta leak en la entrada del negociador")
        return self._leak

    def _ensure_decision(self) -> policy.Decision:
        if self._decision is None:
            leak = self._require_leak()
            self._decision = policy.decide(leak, self._feasibility)  # type: ignore[arg-type]
        return self._decision

    # --- tool bodies (sync) --------------------------------------------------

    def _lookup_cancel_steps(self, merchant: str) -> dict[str, Any]:
        info = lookup_steps(merchant)
        self._steps = {
            "merchant": info.merchant,
            "email_contact": info.email_contact,
            "url_cancel": info.url_cancel,
            "steps": list(info.steps),
            "notes": info.notes,
            "is_generic": info.is_generic,
        }
        return self._steps

    def _draft_cancel_email(self, leak_id: str) -> dict[str, Any]:
        leak = self._require_leak()
        if leak_id != leak.id:
            raise LookupError("leak_id desconocido en esta corrida")
        self._draft = build_cancel(leak, self._user)
        return self._draft

    def _draft_claim_email(self, leak_id: str) -> dict[str, Any]:
        leak = self._require_leak()
        if leak_id != leak.id:
            raise LookupError("leak_id desconocido en esta corrida")
        self._draft = build_claim(leak, self._user)
        return self._draft

    # --- Agent hooks ---------------------------------------------------------

    def dry_plan(self, input: dict) -> list[DryStep]:
        leak = self._require_leak()
        decision = self._ensure_decision()
        if decision.kind == ActionKind.cancel_email:
            return [
                DryStep("lookup_cancel_steps", {"merchant": leak.merchant}),
                DryStep("draft_cancel_email", {"leak_id": leak.id}),
            ]
        if decision.kind == ActionKind.claim_email:
            return [DryStep("draft_claim_email", {"leak_id": leak.id})]
        return []

    def dry_output(self, input: dict, results: dict[str, Any]) -> dict:
        return self._finalize(polish_live=False)

    async def _run_live(self, input: dict) -> dict:
        # Policy decides the kind and deterministic tools build the draft first;
        # the LLM (tier light) may only polish the email's tone.
        results: dict[str, Any] = {}
        for step in self.dry_plan(input):
            args = step.input(results) if callable(step.input) else dict(step.input)
            tool = self.tools.get(step.tool)
            await self.emit("tool_call", f"{self.name} usa {tool.name}", {"tool": tool.name, "input": args})
            try:
                output = tool(**args)
            except Exception as exc:
                await self.emit(
                    "error",
                    f"{tool.name} falló ({type(exc).__name__})",
                    {"tool": tool.name, "error": type(exc).__name__},
                )
                raise AgentError(self.name, f"{tool.name} falló ({type(exc).__name__})", tool=tool.name) from exc
            results[tool.name] = output
            await self.emit("tool_result", f"{tool.name} respondió", {"tool": tool.name, "output": output})
        return await asyncio.to_thread(self._finalize, True)

    async def emit(self, type: Any, message: str, data: dict | None = None) -> None:
        # decision events carry the human explanation at ``data["explain"]``
        output = (data or {}).get("output")
        if type == "decision" and isinstance(output, dict) and "explain" in output:
            data = {**data, "explain": output["explain"]}
        await super().emit(type, message, data)

    def decision_message(self, output: dict) -> str:
        text = output.get("text")
        if isinstance(text, str) and text.strip():
            return text.strip()[:280]
        return "El negociador concluyó"

    # --- action persistence & live tone polish -------------------------------

    def _finalize(self, polish_live: bool) -> dict[str, Any]:
        leak = self._require_leak()
        decision = self._ensure_decision()

        if decision.kind in (ActionKind.cancel_email, ActionKind.claim_email):
            payload = dict(self._draft or {})
            if polish_live and payload:
                payload = self._polish_email_live(payload, decision.kind)
        elif decision.kind == ActionKind.replace_with_miniapp:
            payload = {"app_spec_id": self._app_spec_id}
            if self._feasibility is not None:
                if self._feasibility.family is not None:
                    payload["family"] = self._feasibility.family
                if self._feasibility.reason_es:
                    payload["reason_es"] = self._feasibility.reason_es
        else:
            payload = {}

        action = Action(
            id=_action_id(self.run_id, leak.id),
            leak_id=leak.id,
            kind=decision.kind,
            status="proposed",
            rationale=decision.rationale_es,
            payload=payload,
            executed_at=None,
            result=None,
        )
        storage.save_action(self.run_id, action)
        self._action = action

        explain = decision.explain or narrate.explain_decision(leak, decision.kind, self._feasibility)
        summary = explain["short"]
        return {
            "explain": explain,
            "action_id": action.id,
            "leak_id": action.leak_id,
            "merchant": leak.merchant,
            "kind": action.kind.value,
            "status": action.status,
            "rationale": action.rationale,
            "confidence": decision.confidence,
            "action": action.model_dump(mode="json"),
            "text": summary,
        }

    def _polish_email_live(self, payload: dict[str, Any], kind: ActionKind) -> dict[str, Any]:
        subject = str(payload.get("subject") or "")
        body_text = str(payload.get("body_text") or "")
        if not subject or not body_text:
            return payload

        masked_subject, replacements = _mask_user_pii(subject, self._user)
        masked_body, body_replacements = _mask_user_pii(body_text, self._user)
        replacements.update(body_replacements)

        prompt = (
            f"Tipo de correo: {kind.value}\n"
            f"Asunto actual:\n{masked_subject}\n\n"
            f"Cuerpo actual:\n{masked_body}\n\n"
            "Mejora ligeramente la redacción manteniendo el tono formal en español de México."
        )
        try:
            result = llm.complete(
                prompt,
                system=SYSTEM_PROMPT_ES,
                json_schema=_POLISH_SCHEMA,
                tier=self.tier,
                already_redacted=True,
                run_id=self.run_id,
                agent=self.name,
            )
        except Exception:
            return payload

        data = result.json if isinstance(result.json, dict) else None
        if not data or data.get("stub"):
            return payload

        new_subject = str(data.get("subject") or "").strip()
        new_body = str(data.get("body_text") or "").strip()
        if not new_subject or not new_body:
            return payload

        # Keep required placeholders intact; otherwise fall back to template.
        missing = payload.get("missing_fields") or []
        if "last4" in missing and LAST4_PLACEHOLDER not in new_body:
            return payload
        if "user_name" in missing and NAME_PLACEHOLDER not in new_body:
            return payload

        restored_subject = _unmask_user_pii(new_subject, replacements)
        restored_body = _unmask_user_pii(new_body, replacements)
        updated = dict(payload)
        updated["subject"] = restored_subject
        updated["body_text"] = restored_body
        updated["body_html"] = _text_to_html(restored_body)
        return updated


def build_tools(negotiator: Negotiator) -> ToolRegistry:
    """The negotiator's three tools, bound to ``negotiator``'s current run."""
    return ToolRegistry([
        Tool(
            name="lookup_cancel_steps",
            description_es="Consulta los pasos y contacto para dar de baja un comercio conocido.",
            schema={
                "type": "object",
                "properties": {"merchant": {"type": "string"}},
                "required": ["merchant"],
            },
            fn=negotiator._lookup_cancel_steps,
        ),
        Tool(
            name="draft_cancel_email",
            description_es="Redacta el borrador de correo formal de cancelación para la fuga.",
            schema={
                "type": "object",
                "properties": {"leak_id": {"type": "string"}},
                "required": ["leak_id"],
            },
            fn=negotiator._draft_cancel_email,
        ),
        Tool(
            name="draft_claim_email",
            description_es="Redacta el borrador de correo formal de reclamo por cargo duplicado o comisión.",
            schema={
                "type": "object",
                "properties": {"leak_id": {"type": "string"}},
                "required": ["leak_id"],
            },
            fn=negotiator._draft_claim_email,
        ),
    ])


# --- helpers -----------------------------------------------------------------


def _action_id(run_id: str, leak_id: str) -> str:
    digest = hashlib.sha1(f"{run_id}|{leak_id}".encode("utf-8")).hexdigest()[:16]
    return f"act_{digest}"


def _parse_user(raw: Any) -> UserProfile:
    if isinstance(raw, UserProfile):
        return raw
    if isinstance(raw, dict):
        last4 = raw.get("last4")
        return UserProfile(
            name=str(raw.get("name") or ""),
            email=str(raw.get("email") or ""),
            last4=str(last4) if last4 else None,
        )
    return UserProfile(name="", email="", last4=None)


def _parse_feasibility(raw: Any) -> _FeasibilityAdapter | None:
    if raw is None:
        return None
    if isinstance(raw, dict):
        return _FeasibilityAdapter(
            replaceable=bool(raw.get("replaceable", False)),
            confidence=float(raw.get("confidence", 0.0)),
            family=raw.get("family"),
            reason_es=str(raw.get("reason_es") or ""),
        )
    return _FeasibilityAdapter(
        replaceable=bool(getattr(raw, "replaceable", False)),
        confidence=float(getattr(raw, "confidence", 0.0)),
        family=getattr(raw, "family", None),
        reason_es=str(getattr(raw, "reason_es", "") or ""),
    )


def _mask_user_pii(text: str, user: UserProfile) -> tuple[str, dict[str, str]]:
    replacements: dict[str, str] = {}
    masked = text
    if user.name and user.name.strip():
        name = user.name.strip()
        if name in masked:
            masked = masked.replace(name, NAME_PLACEHOLDER)
            replacements[NAME_PLACEHOLDER] = name
    if user.email and user.email.strip():
        email = user.email.strip()
        if email in masked:
            masked = masked.replace(email, _EMAIL_PLACEHOLDER)
            replacements[_EMAIL_PLACEHOLDER] = email
    if user.last4 and user.last4.strip():
        last4 = user.last4.strip()
        if last4 in masked:
            masked = masked.replace(last4, LAST4_PLACEHOLDER)
            replacements[LAST4_PLACEHOLDER] = last4
    return masked, replacements


def _unmask_user_pii(text: str, replacements: dict[str, str]) -> str:
    restored = text
    for placeholder, original in replacements.items():
        restored = restored.replace(placeholder, original)
    return restored


def _text_to_html(body_text: str) -> str:
    paragraphs = [p.strip() for p in body_text.split("\n\n") if p.strip()]
    parts = [f"<p>{html.escape(p).replace(chr(10), '<br>')}</p>" for p in paragraphs]
    return "\n".join(parts)
