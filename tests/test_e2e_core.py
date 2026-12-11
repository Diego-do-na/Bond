"""End-to-end: synthetic CSVs -> full dry run -> report, actions, mini-app.

Everything runs in-process with `TestClient`, in dry mode (no API key, dry email
provider, no bond-host, Ollama pointed at a closed local port), on a SQLite
file under `tmp_path`. No network. See docs/e2e.md for the sequence.

Known data gap: `data/synthetic/` has no replaceable SaaS (Canva, Netflix,
Microsoft 365... are not in `replace.evaluator.FAMILIES`), so the demo run
yields no `replace_with_miniapp` action. `test_demo_run_proposes_miniapp`
records that as a non-strict xfail; the main test then proposes the mini-app
from a software leak (Alegra) added to the same run, so the rest of the flow
(propose, publish, local runtime, edit) is still exercised end to end.
"""
from __future__ import annotations

import json
import time
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bond.core import config, storage
from bond.core.models import Leak, LeakKind

pytestmark = pytest.mark.e2e

SYNTHETIC_DIR = Path(__file__).resolve().parents[1] / "data" / "synthetic"
EXPECTED = json.loads((SYNTHETIC_DIR / "expected.json").read_text(encoding="utf-8"))
DEMO_USER = {"name": "Usuaria Ficticia Demo", "email": "usuaria.demo@example.com", "last4": "0000"}
RUN_TIMEOUT_S = 30
FINISHED = {"done", "failed"}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # outbox/ lands under tmp_path
    for key in ("ANTHROPIC_API_KEY", "BOND_SECRET", "BOND_HOST_URL", "BOND_HOST_TOKEN",
                "RESEND_API_KEY", "SMTP_HOST", "EMAIL_ALLOWLIST"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("EMAIL_PROVIDER", "dry")
    monkeypatch.setenv("BOND_DB_URL", f"sqlite:///{tmp_path.as_posix()}/bond.db")
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9")  # refused at once, never the network
    config.reset_settings()
    storage.init_db(config.get_settings().bond_db_url)
    from bond.api import routes_apps
    from bond.api.app import create_app

    with TestClient(create_app()) as c:
        yield c
    for host_app in routes_apps._local_hosts.values():
        host_app.state.db.dispose()
    routes_apps._local_hosts.clear()
    storage.init_db("sqlite:///:memory:")  # release the file
    config.reset_settings()


def start_demo_run(client: TestClient) -> str:
    r = client.post("/runs", json={"demo": True})
    assert r.status_code == 202, r.text
    return r.json()["run_id"]


def start_upload_run(client: TestClient) -> str:
    """Same synthetic CSVs as multipart upload, with a synthetic user profile.

    The demo path always runs with an empty `UserProfile`, and every
    `email_contact` in `data/cancel_steps.yaml` is empty, so a demo cancellation
    has no recipient and `missing_fields` (it confirms as `failed`). The upload
    path carries name/email/last4, which makes a sendable cancellation.
    """
    files = [("files[]", (p.name, p.read_bytes(), "text/csv")) for p in sorted(SYNTHETIC_DIR.glob("*.csv"))]
    r = client.post("/runs", files=files, data=DEMO_USER)
    assert r.status_code == 202, r.text
    return r.json()["run_id"]


def wait_finished(client: TestClient, run_id: str) -> dict:
    """Poll GET /runs/{id} until a terminal status, at most RUN_TIMEOUT_S."""
    deadline = time.monotonic() + RUN_TIMEOUT_S
    while True:
        r = client.get(f"/runs/{run_id}")
        assert r.status_code == 200, r.text
        body = r.json()
        if body["status"] in FINISHED:
            return body
        assert time.monotonic() < deadline, f"run still {body['status']!r} after {RUN_TIMEOUT_S}s"
        time.sleep(0.1)


# expected.json (generator) names fee types in English; leaks.fees uses Spanish ones.
FEE_TYPES = {"account_maintenance": "manejo_de_cuenta", "annual_fee": "anualidad"}


def leak_key(leak: dict) -> tuple[str, str]:
    """(kind, merchant) with fees keyed by fee_type: their merchant is 'Comisión bancaria: <label>'."""
    if leak["kind"] == "avoidable_fee":
        fee_type = leak.get("fee_type") or (leak.get("details") or {}).get("fee_type")
        return leak["kind"], f"fee:{FEE_TYPES.get(fee_type, fee_type)}"
    return leak["kind"], leak["merchant"]


def add_replaceable_leak(run_id: str) -> str:
    """Append a software ghost subscription the evaluator can replace (Alegra -> cotizaciones)."""
    leak = Leak(
        id="leak-e2e-alegra", kind=LeakKind.ghost_subscription, merchant="Alegra",
        monthly_amount=Decimal("299.00"), annual_amount=Decimal("3588.00"), confidence=0.8,
        evidence=["tx-e2e-1", "tx-e2e-2", "tx-e2e-3"], summary="Pagas Alegra y no lo usas.",
        details={"category": "software"},
    )
    storage.save_leaks(run_id, [*storage.load_leaks(run_id), leak])  # save_leaks replaces the list
    return leak.id


def test_demo_run_end_to_end(client):
    timings: dict[str, float] = {}
    t0 = time.monotonic()

    # 1. demo run on data/synthetic/*.csv, polled until done
    run_id = start_demo_run(client)
    run = wait_finished(client, run_id)
    timings["run"] = time.monotonic() - t0
    assert run["status"] == "done"
    assert 0 < run["transactions_count"] <= EXPECTED["total_transactions"]

    # 2. the report has every planted leak
    r = client.get(f"/runs/{run_id}/report")
    assert r.status_code == 200, r.text
    report = r.json()
    found = {leak_key(leak): leak for leak in report["leaks"]}
    for expected in EXPECTED["leaks"]:
        key = leak_key(expected)
        assert key in found, f"missing leak {key}; got {sorted(found)}"
        if expected["kind"] == "ghost_subscription":
            assert Decimal(str(found[key]["monthly_amount"])) == Decimal(expected["monthly"])
    assert Decimal(str(report["total_annual"])) > 0

    # 3. actions: cancellations and claims come straight from the run
    r = client.get(f"/runs/{run_id}/actions")
    assert r.status_code == 200, r.text
    actions = r.json()
    kinds = {a["kind"] for a in actions}
    assert {"cancel_email", "claim_email"} <= kinds, kinds
    assert all(a["status"] == "proposed" and a["confirm_token"] for a in actions)
    timings["report+actions"] = time.monotonic() - t0 - timings["run"]

    # 4. confirming a cancellation sends it (dry) and leaves one .eml in outbox/.
    #    Needs a run with a user profile (see start_upload_run).
    upload_run_id = start_upload_run(client)
    assert wait_finished(client, upload_run_id)["status"] == "done"
    upload_actions = client.get(f"/runs/{upload_run_id}/actions").json()
    cancel = next(a for a in upload_actions
                  if a["kind"] == "cancel_email" and a["payload"].get("to") and not a["payload"].get("missing_fields"))
    r = client.post(f"/actions/{cancel['id']}/confirm", json={"token": cancel["confirm_token"]})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "sent", r.json()
    assert len(list(Path("outbox").glob("*.eml"))) == 1

    # 5. propose + publish a mini-app (see module docstring for the data gap)
    replace = next((a for a in actions if a["kind"] == "replace_with_miniapp"), None)
    leak_id = replace["leak_id"] if replace else add_replaceable_leak(run_id)
    r = client.post("/apps/propose", json={"run_id": run_id, "leak_id": leak_id})
    assert r.status_code == 200, r.text
    spec_id = r.json()["spec_id"]
    family = r.json()["family"]
    r = client.post(f"/apps/{spec_id}/publish", json={"run_id": run_id})
    assert r.status_code == 200, r.text
    published = r.json()
    assert published["mode"] == "local" and published["version"] == 1
    assert published["url"].startswith("http://localhost") and published["url"].endswith(f"/a/{spec_id}")

    # 6. the local runtime serves the spec
    r = client.get(f"/a/{spec_id}/spec")
    assert r.status_code == 200 and r.json()["id"] == spec_id

    # 7. a natural-language edit (dry rules) bumps the version, also in the runtime
    table = r.json()["tables"][0]["name"]
    r = client.post(f"/apps/{spec_id}/edit", json={"instruction": f"agrega campo descuento a {table}"})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 2
    assert client.get(f"/a/{spec_id}/spec").json()["version"] == 2
    timings["actions+apps"] = time.monotonic() - t0 - timings["run"] - timings["report+actions"]
    timings["total"] = time.monotonic() - t0
    print(f"\ne2e timings (s), family={family}: " + ", ".join(f"{k}={v:.2f}" for k, v in timings.items()))


@pytest.mark.xfail(reason="data/synthetic has no replaceable SaaS; needs a generator change", strict=False)
def test_demo_run_proposes_miniapp(client):
    run_id = start_demo_run(client)
    assert wait_finished(client, run_id)["status"] == "done"
    kinds = {a["kind"] for a in client.get(f"/runs/{run_id}/actions").json()}
    assert "replace_with_miniapp" in kinds
