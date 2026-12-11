from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bond.api import routes_upload
from bond.api.app import create_app
from bond.core import storage


@pytest.fixture
def client(tmp_path, monkeypatch):
    storage.init_db(f"sqlite:///{tmp_path / 'upload.db'}")
    calls = []

    async def fake_execute_run(run_id, file_paths, user):
        calls.append((run_id, list(file_paths), user))

    monkeypatch.setattr(routes_upload, "execute_run", fake_execute_run)
    with TestClient(create_app()) as test_client:
        yield test_client, calls
    storage.init_db("sqlite:///:memory:")


def test_upload_creates_queued_run_and_returns_run_id(client):
    test_client, calls = client
    response = test_client.post(
        "/runs",
        files={"files[]": ("statement.csv", b"date,amount\n2026-01-01,10\n", "text/csv")},
        data={"name": "Ana López", "email": "ana@example.mx", "last4": "1234"},
    )

    assert response.status_code == 202
    run_id = response.json()["run_id"]
    assert run_id
    assert storage.load_run(run_id).status == "queued"
    assert calls[0][0] == run_id
    assert len(calls[0][1]) == 1
    assert calls[0][1][0].suffix == ".csv"
    assert not str(calls[0][1][0]).startswith(str(Path.cwd()))
    assert calls[0][2].name == "Ana López"
    assert calls[0][2].email == "ana@example.mx"
    assert calls[0][2].last4 == "1234"


def test_invalid_extension_returns_validation_error(client):
    test_client, calls = client
    response = test_client.post(
        "/runs",
        files={"files[]": ("statement.txt", b"not a statement", "text/plain")},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert calls == []


def test_upload_rejects_more_than_twelve_files(client):
    test_client, calls = client
    response = test_client.post(
        "/runs",
        files=[
            ("files[]", (f"statement-{index}.csv", b"data", "text/csv"))
            for index in range(13)
        ],
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert calls == []


def test_upload_rejects_files_over_ten_megabytes(client):
    test_client, calls = client
    response = test_client.post(
        "/runs",
        files={
            "files[]": (
                "statement.csv",
                b"x" * (10 * 1024 * 1024 + 1),
                "text/csv",
            )
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert calls == []


def test_demo_queues_synthetic_files(client):
    test_client, calls = client
    response = test_client.post("/runs", json={"demo": True})

    assert response.status_code == 202
    assert response.json()["run_id"] == calls[0][0]
    assert len(calls[0][1]) == 6
    assert all(path.suffix == ".csv" for path in calls[0][1])
    assert all(not path.exists() for path in calls[0][1])
