"""Builder: the specialist that evaluates, proposes and publishes a mini-app.

``Builder(bus, run_id)`` is an ``Agent`` named ``"builder"`` with three tools,
registered in this file by ``build_tools``:

* ``evaluate_replacement(leak_id)``: ``replace.evaluator.evaluate`` on that
  leak of the input -> ``{leak_id, merchant, replaceable, family, reason_es,
  confidence}``.
* ``propose_miniapp(family)``: ``replace.generator.propose_spec`` with the leak's
  merchant and the business context, checks it with ``validator.assert_valid``
  and saves it with ``storage.save_spec(spec, run_id=...)`` -> ``{spec_id, name,
  family, version, tables, table_names}``. It refuses a family the evaluator did
  not approve for this run.
* ``publish_miniapp(spec_id)``: loads the saved spec and calls
  ``replace.publish.publish`` -> ``{spec_id, name, url, app_id, version, mode}``
  (plus ``remote_error`` after a fallback to local mode).

Two kinds of input:

**Propose** ``{"leak": Leak | dict, "user": dict, "business_context": str | dict}``
    evaluate_replacement, then propose_miniapp only if the leak is replaceable.
    Output: ``{action: "propose", leak_id, merchant, replaceable, family,
    reason_es, spec_id?, name?, tables?, table_names?, text}``. The ``decision``
    event says "Propongo {name} con {n} tablas", or why nothing is proposed.
    Nothing is published in this mode: the publish tool is not even offered.

**Publish** ``{"publish": True, "spec_id": "..."}``
    Sent by the API after the user confirms. Only publish_miniapp is offered;
    its ``tool_result`` event carries the URL. Output: ``{action: "publish",
    spec_id, name, url, app_id, version, mode, text}``.

Modes (see ``agents.base``): in **dry** the plan is fixed (the evaluator's rules
decide whether there is a propose step, and ``propose_spec`` returns the
family's example); in **live** Claude drives the same tools with
``SYSTEM_PROMPT_ES``. In both, the output is built from what the tools actually
returned, not from the model's text.

``business_context`` may be a string (the line of business) or a dict with
``business`` / ``giro`` and ``notes``. ``user`` is accepted but never sent to
the model or into the spec (it may hold the user's name).

Privacy: tools receive ids and family names, never transactions; the leak must
come from the redacted run (``summary`` and ``evidence`` are not sent to the
generator, only the merchant).
"""

from __future__ import annotations

from typing import Any

from bond.agents import narrate
from bond.agents.base import Agent, DryStep
from bond.agents.tools import Tool, ToolRegistry
from bond.core import storage
from bond.core.events import EventBus
from bond.core.models import Leak
from bond.replace.evaluator import evaluate
from bond.replace.generator import propose_spec
from bond.replace.publish import publish
from bond.replace.validator import assert_valid

__all__ = ["SYSTEM_PROMPT_ES", "Builder", "build_tools"]

SYSTEM_PROMPT_ES = """\
Eres el constructor de Bond. Tu trabajo es decidir si un software de pago que el
usuario ya no aprovecha se puede sustituir por una mini-app propia y, si se
puede, proponerla.

Si te piden proponer:
1. Llama a evaluate_replacement con el leak_id.
2. Si replaceable es true, llama a propose_miniapp con la familia que devolvió.
   Si es false, no propongas nada.
3. Termina con una frase en español de México: "Propongo <nombre> con <n> tablas"
   o la razón por la que no conviene reemplazarlo.

Si te piden publicar, llama a publish_miniapp con el spec_id y termina con la URL.
Nunca publiques si no te lo piden. No inventes familias, ids ni URLs.
"""

_PROPOSE_TOOLS = ("evaluate_replacement", "propose_miniapp")
_PUBLISH_TOOLS = ("publish_miniapp",)


class Builder(Agent):
    """See the module docstring."""

    def __init__(self, bus: EventBus, run_id: str) -> None:
        self._all_tools = build_tools(self)
        super().__init__("builder", SYSTEM_PROMPT_ES, self._all_tools, bus, run_id)
        self._reset({})

    async def run(self, input: dict) -> dict:
        self._reset(input)
        allowed = _PUBLISH_TOOLS if self._publishing else _PROPOSE_TOOLS
        self.tools = ToolRegistry([t for t in self._all_tools if t.name in allowed])
        return await super().run(input)

    # --- state for one run -------------------------------------------------------

    def _reset(self, input: dict) -> None:
        self._input = input
        self._publishing = bool(input.get("publish"))
        self._leak: Leak | None = None
        if not self._publishing and "leak" in input:
            self._leak = Leak.model_validate(input["leak"])
        self._evaluation: dict | None = None
        self._proposal: dict | None = None
        self._published: dict | None = None

    def _context(self) -> dict:
        ctx = self._input.get("business_context")
        if isinstance(ctx, dict):
            business, notes = ctx.get("business") or ctx.get("giro"), ctx.get("notes")
        else:
            business, notes = ctx, None
        return {"merchant": self._leak.merchant if self._leak else None, "business": business, "notes": notes}

    # --- tool bodies (sync: in live mode they run in a worker thread) -------------

    def _evaluate_replacement(self, leak_id: str) -> dict:
        if self._leak is None or leak_id != self._leak.id:
            raise LookupError("leak_id desconocido en esta corrida")
        verdict = evaluate(self._leak, run_id=self.run_id)
        self._evaluation = {"leak_id": self._leak.id, "merchant": self._leak.merchant, **verdict.model_dump()}
        return self._evaluation

    def _propose_miniapp(self, family: str) -> dict:
        approved = self._evaluation
        if not approved or not approved["replaceable"] or approved["family"] != family:
            raise PermissionError("la familia no fue aprobada por evaluate_replacement")
        spec = propose_spec(family, self._context(), run_id=self.run_id)
        assert_valid(spec)
        storage.save_spec(spec, run_id=self.run_id)
        self._proposal = {
            "spec_id": spec.id,
            "name": spec.name,
            "family": family,
            "version": spec.version,
            "tables": len(spec.tables),
            "table_names": [t.name for t in spec.tables],
        }
        return self._proposal

    def _publish_miniapp(self, spec_id: str) -> dict:
        if not self._publishing:
            raise PermissionError("publicar requiere la confirmación del usuario")
        if spec_id != self._input.get("spec_id"):
            raise LookupError("spec_id distinto al confirmado")
        spec = storage.load_spec(spec_id)
        if spec is None:
            raise LookupError("no hay una mini-app guardada con ese spec_id")
        result = publish(spec, run_id=self.run_id)
        self._published = {
            "spec_id": spec.id,
            "name": spec.name,
            "url": result.url,
            "app_id": result.app_id,
            "version": result.version,
            "mode": result.mode,
        }
        if result.event is not None and "remote_error" in result.event.data:
            self._published["remote_error"] = result.event.data["remote_error"]
        return self._published

    # --- Agent hooks ---------------------------------------------------------------

    def dry_plan(self, input: dict) -> list[DryStep]:
        if self._publishing:
            return [DryStep("publish_miniapp", {"spec_id": input.get("spec_id")})]
        if self._leak is None:
            raise ValueError("falta leak en la entrada del constructor")
        steps = [DryStep("evaluate_replacement", {"leak_id": self._leak.id})]
        # Dry evaluation is pure rules, so the plan can know the verdict up front.
        verdict = evaluate(self._leak, run_id=self.run_id)
        if verdict.replaceable:
            steps.append(DryStep("propose_miniapp", {"family": verdict.family}))
        return steps

    def dry_output(self, input: dict, results: dict[str, Any]) -> dict:
        return self._output()

    def parse_output(self, result) -> dict:
        return self._output()

    def build_prompt(self, input: dict) -> str:
        if self._publishing:
            return f"Publica la mini-app confirmada por el usuario. spec_id: {input.get('spec_id')}"
        if self._leak is None:
            raise ValueError("falta leak en la entrada del constructor")
        ctx = self._context()
        return (
            "Evalúa si conviene reemplazar este servicio con una mini-app y, si sí, propónla.\n"
            f"leak_id: {self._leak.id}\n"
            f"Servicio: {self._leak.merchant}\n"
            f"Tipo de fuga: {self._leak.kind.value}\n"
            f"Monto mensual (MXN): {self._leak.monthly_amount}\n"
            f"Giro del negocio: {ctx['business'] or 'no se sabe'}"
        )

    async def emit(self, type: Any, message: str, data: dict | None = None) -> None:
        # decision events carry the human explanation at ``data["explain"]``
        output = (data or {}).get("output")
        if type == "decision" and isinstance(output, dict) and "explain" in output:
            data = {**data, "explain": output["explain"]}
        await super().emit(type, message, data)

    def decision_message(self, output: dict) -> str:
        return output.get("text") or "El constructor concluyó"

    def _output(self) -> dict:
        if self._publishing:
            if self._published is None:
                return {"action": "publish", "spec_id": self._input.get("spec_id"), "url": None,
                        "text": "No se publicó la mini-app."}
            return {"action": "publish", **self._published,
                    "text": f"Publiqué {self._published['name']} en {self._published['url']}"}

        out: dict[str, Any] = {"action": "propose", "leak_id": self._leak.id if self._leak else None,
                               "merchant": self._leak.merchant if self._leak else None}
        if self._evaluation is None:
            return {**out, "replaceable": False, "family": None, "reason_es": None,
                    "text": "No se evaluó la fuga."}
        out.update(replaceable=self._evaluation["replaceable"], family=self._evaluation["family"],
                   reason_es=self._evaluation["reason_es"])
        if self._proposal is not None:
            p = self._proposal
            out.update(spec_id=p["spec_id"], name=p["name"], tables=p["tables"], table_names=p["table_names"])
            out["text"] = f"Propongo {p['name']} con {p['tables']} tablas"
        elif self._evaluation["replaceable"]:
            out["text"] = f"{out['merchant']} se puede reemplazar, pero no se propuso una mini-app."
        else:
            out["text"] = f"No propongo una mini-app para {out['merchant']}: {self._evaluation['reason_es']}"
        out["explain"] = narrate.explain_replacement(
            out["merchant"] or "este servicio",
            replaceable=bool(out["replaceable"]),
            family=out["family"],
            reason=out["reason_es"],
            name=out.get("name"),
            tables=out.get("tables"),
        )
        return out


def build_tools(builder: Builder) -> ToolRegistry:
    """The builder's three tools, bound to ``builder``'s current run."""
    return ToolRegistry([
        Tool(
            name="evaluate_replacement",
            description_es="Evalúa si el servicio de la fuga se puede reemplazar con una mini-app y de qué familia.",
            schema={"type": "object", "properties": {"leak_id": {"type": "string"}}, "required": ["leak_id"]},
            fn=builder._evaluate_replacement,
        ),
        Tool(
            name="propose_miniapp",
            description_es="Diseña la mini-app de la familia aprobada, la valida y la guarda. Devuelve su spec_id.",
            schema={"type": "object", "properties": {"family": {"type": "string"}}, "required": ["family"]},
            fn=builder._propose_miniapp,
        ),
        Tool(
            name="publish_miniapp",
            description_es="Publica la mini-app guardada y devuelve su URL. Solo con confirmación del usuario.",
            schema={"type": "object", "properties": {"spec_id": {"type": "string"}}, "required": ["spec_id"]},
            fn=builder._publish_miniapp,
        ),
    ])
