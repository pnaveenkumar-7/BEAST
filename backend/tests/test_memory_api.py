import io
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from sqlalchemy.orm import Session, sessionmaker

from app.auth.service import create_user


@pytest.fixture()
def auth_headers(client: TestClient, owner: None) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "correct-horse-battery-staple"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_memory(client: TestClient, headers: dict[str, str], **kwargs: Any) -> dict[str, Any]:
    payload = {"category": "note", "content": "Default memory"}
    payload.update(kwargs)
    response = client.post("/api/v1/memories", headers=headers, json=payload)
    assert response.status_code == 201
    return response.json()


def new_conversation(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post(
        "/api/v1/conversations",
        headers=headers,
        json={"title": "Knowledge chat"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def send_message(
    client: TestClient,
    headers: dict[str, str],
    conversation_id: str,
    content: str,
) -> dict[str, Any]:
    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": content},
    )
    assert response.status_code == 200
    return response.json()


def test_memory_crud_search_and_owner_isolation(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    memory = create_memory(
        client,
        auth_headers,
        category="preference",
        content="Prefer concise answers in British English",
        source="setup",
    )
    memory_id = memory["id"]

    listed = client.get("/api/v1/memories", headers=auth_headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [memory_id]

    filtered = client.get(
        "/api/v1/memories", headers=auth_headers, params={"category": "fact"}
    )
    assert filtered.json() == []

    found = client.get(
        "/api/v1/memories/search", headers=auth_headers, params={"q": "concise"}
    )
    assert found.status_code == 200
    assert found.json()[0]["id"] == memory_id
    assert found.json()[0]["score"] > 0

    corrected = client.patch(
        f"/api/v1/memories/{memory_id}",
        headers=auth_headers,
        json={"content": "Prefer short answers in Australian English"},
    )
    assert corrected.status_code == 200
    assert "Australian" in corrected.json()["content"]

    with session_factory() as db:
        create_user(db, "intruder", "another-strong-password")

    login = client.post(
        "/api/v1/auth/login",
        json={"username": "intruder", "password": "another-strong-password"},
    )
    assert login.status_code == 200
    intruder_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    denied = client.get(f"/api/v1/memories/{memory_id}", headers=intruder_headers)
    assert denied.status_code == 404

    denied_update = client.patch(
        f"/api/v1/memories/{memory_id}",
        headers=intruder_headers,
        json={"content": "overwritten"},
    )
    assert denied_update.status_code == 404

    assert client.get("/api/v1/memories", headers=intruder_headers).json() == []
    delete = client.delete(f"/api/v1/memories/{memory_id}", headers=auth_headers)
    assert delete.status_code == 204
    assert client.get("/api/v1/memories", headers=auth_headers).json() == []


def test_document_text_ingestion_search_and_delete(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    text = (
        "Project Atlas uses a nightly backup window.\n\n"
        "The backup volume is named atlas-backup and retains seven daily copies.\n"
    )
    created = client.post(
        "/api/v1/documents",
        headers=auth_headers,
        json={"source_ref": "atlas-notes.txt", "text": text},
    )
    assert created.status_code == 201
    document = created.json()
    assert document["status"] == "INDEXED"
    assert document["chunk_count"] == 1

    detail = client.get(f"/api/v1/documents/{document['id']}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["chunks"][0]["page_ref"] is None
    assert "atlas-backup" in detail.json()["chunks"][0]["text"]

    found = client.get(
        "/api/v1/documents/search", headers=auth_headers, params={"q": "backup volume"}
    )
    assert found.status_code == 200
    assert found.json()[0]["document_id"] == document["id"]
    assert "atlas-backup" in found.json()[0]["snippet"]

    duplicate = client.post(
        "/api/v1/documents",
        headers=auth_headers,
        json={"source_ref": "atlas-notes.txt", "text": text},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "DOCUMENT_EXISTS"

    removed = client.delete(f"/api/v1/documents/{document['id']}", headers=auth_headers)
    assert removed.status_code == 204
    assert client.get(
        "/api/v1/documents/search", headers=auth_headers, params={"q": "atlas-backup"}
    ).json() == []


def test_document_upload_and_unreadable_pdf(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    response = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={
            "file": (
                "field-notes.txt",
                b"Meeting notes mention the Beast prototype.",
                "text/plain",
            )
        },
    )
    assert response.status_code == 201
    assert response.json()["source_ref"] == "field-notes.txt"

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buffer = io.BytesIO()
    writer.write(buffer)
    pdf = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("empty.pdf", buffer.getvalue(), "application/pdf")},
    )
    assert pdf.status_code == 400
    assert pdf.json()["code"] == "DOCUMENT_EMPTY"


def test_document_owner_isolation(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    created = client.post(
        "/api/v1/documents",
        headers=auth_headers,
        json={"source_ref": "private.txt", "text": "Project Beast secret roadmap details"},
    )
    assert created.status_code == 201

    with session_factory() as db:
        create_user(db, "other-owner", "another-strong-password")

    login = client.post(
        "/api/v1/auth/login",
        json={"username": "other-owner", "password": "another-strong-password"},
    )
    other_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get("/api/v1/documents", headers=other_headers).json() == []
    assert client.get(
        "/api/v1/documents/search", headers=other_headers, params={"q": "Beast"}
    ).json() == []
    assert client.get(
        f"/api/v1/documents/{created.json()['id']}", headers=other_headers
    ).status_code == 404


def test_chat_memory_and_document_commands(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    conversation_id = new_conversation(client, auth_headers)

    saved = send_message(
        client,
        auth_headers,
        conversation_id,
        "remember preference: Keep plans short and show exact paths",
    )
    assert saved["proposal"]["plan"] is None
    assert "Saved to memory" in saved["assistant_message"]["content"]
    assert client.get("/api/v1/memories", headers=auth_headers).json()[0][
        "content"
    ] == "Keep plans short and show exact paths"

    recalled = send_message(
        client, auth_headers, conversation_id, "recall exact paths"
    )
    assert recalled["proposal"]["memory_hits"][0]["category"] == "preference"
    assert "user-provided data" in " ".join(recalled["proposal"]["warnings"])

    client.post(
        "/api/v1/documents",
        headers=auth_headers,
        json={
            "source_ref": "runbook.txt",
            "text": "The recovery runbook says to restore the atlas-backup volume first.",
        },
    )
    found = send_message(
        client, auth_headers, conversation_id, "search documents atlas-backup"
    )
    assert found["proposal"]["document_hits"][0]["source_ref"] == "runbook.txt"
    assert "untrusted data" in " ".join(found["proposal"]["warnings"])
