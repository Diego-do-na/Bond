#!/usr/bin/env python3
"""Seed the live demo: wipe local state and load a believable five-month history.

What it leaves behind (all synthetic, no network, dry mode):

* runs ``demo-2026-06`` .. ``demo-2026-10`` (history, origin ``demo``);
* ``data/demo_drop/2026-11.csv``, the statement to drop into the bandeja on camera;
* 3 pinned widgets, the custom agent "Uber > $1,500", the published cotizador;
* Sports World as ``resolved_verified`` with its savings verification;
* open proposals and 2 sample conversations.

Usage: ``python scripts/seed_demo.py [--drop-dir DIR]``. Also called by
``POST /v2/demo/reset`` (only with ``BOND_DEMO=1``). Running it twice gives the
same result: the first step erases everything.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

SYNTHETIC = ROOT / "data" / "synthetic"
DEMO_DROP = ROOT / "data" / "demo_drop"
HISTORY_MONTHS = ("2026-06", "2026-07", "2026-08", "2026-09", "2026-10")
DROP_MONTH = "2026-11"
AGENT_NAME = "Uber > $1,500"
AGENT_TEXT = "Avísame si gasto en Uber pasa de $1,500 al mes"
_PROCESSED_DIRS = ("procesados", "con_error")

CONVERSATIONS = (
    ("¿Cuánto gasté en comida este mes?", "¿Y el mes pasado?"),
    ("¿Cuáles son mis suscripciones?", "¿Cuánto me cuestan en total?"),
)


def _clear_dir(path: Path) -> int:
    if not path.is_dir():
        return 0
    count = sum(1 for p in path.rglob("*") if p.is_file())
    for child in path.iterdir():
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    return count


def wipe() -> None:
    """Erase every table, the audit log, runtime registries, outbox and processed bandeja files."""
    from sqlalchemy import delete

    from bond.actions.sender import OUTBOX_DIR
    from bond.core import storage
    from bond.core.config import get_settings
    from bond.privacy.audit import AuditLog
    from bond.product import agents_registry, custom_agents

    storage.init_db()
    with storage._transaction() as session:
        for table in reversed(storage.Base.metadata.sorted_tables):
            session.execute(delete(table))
    AuditLog.get().clear()
    agents_registry.reset_runtime()
    custom_agents.reset_runtime()
    _clear_dir(OUTBOX_DIR)
    watch = Path(get_settings().bond_watch_dir)
    for name in _PROCESSED_DIRS:
        _clear_dir(watch / name)


def load_history() -> int:
    """Store the five history months as finished runs; returns the transaction count."""
    from bond.core import storage
    from bond.ingest.pipeline import load_files
    from bond.leaks.report import detect_all

    total = 0
    seen: list = []
    for month in HISTORY_MONTHS:
        result = load_files([SYNTHETIC / f"{month}.csv"])
        if result.errors:
            raise RuntimeError(f"No se pudo leer el estado de cuenta de {month}.")
        run_id = f"demo-{month}"
        seen.extend(result.transactions)
        storage.save_run(run_id, status="done")
        storage.save_transactions(run_id, result.transactions)
        # recurring leaks need several months: each run reports what the history so far shows
        storage.save_leaks(run_id, detect_all(list(seen)))
        total += len(result.transactions)
    return total


def prepare_drop(drop_dir: Path) -> int:
    """Leave only the November statement in ``drop_dir``."""
    drop_dir.mkdir(parents=True, exist_ok=True)
    _clear_dir(drop_dir)
    shutil.copy2(SYNTHETIC / f"{DROP_MONTH}.csv", drop_dir / f"{DROP_MONTH}.csv")
    return 1


def pin_widgets() -> int:
    from bond.api.v2.schemas import WidgetCreate, WidgetQuery, WidgetSlots
    from bond.product import widgets
    from bond.product import workspace as ws

    month = ws.parse_period("month")
    quarter = ws.parse_period("quarter")
    specs = (
        ("Gasto en comida este mes", "spend_total",
         WidgetSlots(metric="spend", category="Comida", period=month)),
        ("Suscripciones del trimestre", "spend_total",
         WidgetSlots(metric="spend", category="Suscripciones", period=quarter)),
        ("Ingresos vs gastos", "balance", WidgetSlots(metric="balance", period=month)),
    )
    for title, intent, slots in specs:
        widgets.create(WidgetCreate(title=title, query=WidgetQuery(intent=intent, slots=slots)))
    return len(specs)


def create_agent() -> int:
    from bond.product import custom_agents

    spec, _warnings = custom_agents.draft_dry(AGENT_TEXT)
    spec = spec.model_copy(update={"name": AGENT_NAME})
    custom_agents.create(spec)
    return 1


def publish_cotizador() -> int:
    from bond.replace import publish as publisher
    from bond.replace import templates

    publisher.publish(templates.build_template("cotizador"), run_id=None)
    return 1


def verify_sports_world() -> int:
    """Sports World: cancelled, charge gone, savings verified (by the system, not the user)."""
    from bond.core import storage
    from bond.product import leak_state
    from bond.product import workspace as ws
    from bond.product.tables import SavingsVerificationRow

    for leak, status in ws.leaks():
        if "sports world" not in (leak.merchant or "").lower() or status == "resolved_verified":
            continue
        leak_state.mark_sent(leak.id, by="agent:negotiator")
        evidence = [
            tx.id for tx in ws.transactions()
            if "sports world" in (tx.merchant or tx.description or "").lower()
        ][-1:]
        with storage._transaction() as session:
            session.add(SavingsVerificationRow(
                leak_id=leak.id, verified_period=HISTORY_MONTHS[-1], run_id=f"demo-{HISTORY_MONTHS[-1]}",
                annual_amount=leak.annual_amount, evidence=evidence,
            ))
        leak_state.set_status(
            leak.id, "resolved_verified", by="agent:verifier", run_id=f"demo-{HISTORY_MONTHS[-1]}",
            note="Sports World ya no te cobra: el ahorro quedó confirmado.",
        )
        return 1
    return 0


def make_proposals() -> int:
    from bond.product import proposals

    return len(proposals.regenerate())


def sample_conversations() -> int:
    from bond.agents import consultant

    count = 0
    for questions in CONVERSATIONS:
        conversation_id = None
        for question in questions:
            answer = consultant.ask(question, conversation_id)
            conversation_id = answer.conversation_id
        count += 1
    return count


def seed(drop_dir: Path | None = None) -> dict[str, int]:
    """Wipe and load the whole demo; returns counts for ``DemoResetResult.seeded``."""
    from bond.core import storage
    from bond.product import agents_registry, custom_agents
    from bond.product import workspace as ws

    wipe()
    seeded = {"runs": len(HISTORY_MONTHS), "transactions": load_history()}
    env_drop = os.environ.get("BOND_DEMO_DROP_DIR")
    seeded["drop_files"] = prepare_drop(drop_dir or (Path(env_drop) if env_drop else DEMO_DROP))
    seeded["leaks"] = len(ws.leaks())
    seeded["verified_leaks"] = verify_sports_world()
    seeded["widgets"] = pin_widgets()
    seeded["agents"] = create_agent()
    seeded["apps"] = publish_cotizador()
    seeded["proposals"] = make_proposals()
    seeded["conversations"] = sample_conversations()
    del storage, agents_registry, custom_agents
    return seeded


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--drop-dir", type=Path, default=DEMO_DROP)
    args = parser.parse_args()
    seeded = seed(args.drop_dir)
    print("Demo lista:")
    for key, value in seeded.items():
        print(f"  {key}: {value}")
    print(f"Suelta {args.drop_dir / (DROP_MONTH + '.csv')} en la bandeja durante el video.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
