# Cómo explican los agentes

Cada decisión de Bond (detectar una fuga, cancelar, reclamar, reemplazar, ignorar o solo avisar) trae una explicación en tres niveles. Se genera con funciones puras en `src/bond/agents/narrate.py`, sin red ni LLM, y viaja en `AgentEvent.data["explain"]` con la forma de `Explain` (ver `docs/contratos-v2.md`).

## Los tres niveles

| Nivel | Campo | Qué es |
| --- | --- | --- |
| 1 | `short` | Una frase natural. Montos con `$` y formato (`$1,099`), sin números crudos de confianza ni "porque La categoría…". |
| 2 | `detail` | 2–3 frases con la evidencia: cuánto, desde cuándo, qué tan segura es la detección (en palabras). |
| 3 | `method` + `trace` | La regla y los umbrales aplicados, y los pasos (`detect`, `policy.decide`) con sus entradas. |

### Ejemplo (cancelar una suscripción olvidada)

```json
{
  "short": "Cancela Sports World: pagas $1,099 al mes y no hay señales de uso que lo justifiquen.",
  "detail": "Es un cargo recurrente que suma $13,188 al año. Estamos muy segura de que es una fuga, así que dejo listo un correo de cancelación.",
  "method": "Una suscripción recurrente con seguridad de 60 % o más se propone cancelar; si es software reemplazable, se propone una mini-app.",
  "trace": [
    {"step": 1, "tool": "auditor.detect", "input": {"kind": "ghost_subscription", "annual": "13188.00", "confidence_pct": 90}, "output_summary": "ghost_subscription, seguridad 90 %", "ms": 0},
    {"step": 2, "tool": "policy.decide", "input": {"rule": "ghost.cancel", "ghost_confidence_threshold_pct": 60}, "output_summary": "cancel_email", "ms": 0}
  ]
}
```

## Qué cubre

- **Fugas** (`explain_leak`): fantasma, aumento de precio, cobro duplicado, comisión evitable, prueba gratis convertida, comisión por divisas y servicios traslapados.
- **Decisiones** (`explain_decision`, `explain_action`): cancelar, reclamar, reemplazar con mini-app, ignorar y solo reportar. `bond.agents.policy.decide` devuelve la explicación en `Decision.explain`; `rationale_es` es su `short`.
- **Reemplazos** (`explain_replacement`): el veredicto del constructor.

## Dónde aparece

- Coordinador: el mensaje del plan es una frase (no una lista "1) 2) 3)") y cada decisión por fuga usa `explain.short` como mensaje.
- Negociador: el evento `decision` lleva `data.explain`; `Action.rationale` es el `short`.
- Constructor: `data.explain` en su evento `decision`.

## Reglas de redacción

Español de México, sin confianza cruda (`0.85`), sin montos sin `$`, sin descripciones de transacciones. Las pruebas están en `tests/test_narrate.py`.
