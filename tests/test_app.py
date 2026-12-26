import pytest
from fastapi.testclient import TestClient

from mortgage_doc_ai.app import app
from mortgage_doc_ai.samples import build_cases


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return TestClient(app)


def test_upload_preview_and_download(client):
    files = [
        ("files", (name, data, "application/pdf")) for name, data in build_cases()["clean-file"]
    ]
    response = client.post("/api/cases", files=files)
    assert response.status_code == 200
    body = response.json()
    assert body["report"]["status"] == "ready_for_underwriter"
    base = f"/api/cases/{body['id']}"
    assert client.get(f"{base}/documents/0/pages/1.png").content.startswith(b"\x89PNG")
    assert client.get(f"{base}/report.xlsx").content.startswith(b"PK")
    assert client.get(f"{base}/documents/9/pages/1.png").status_code == 404


def test_rejects_files_that_are_not_pdf(client):
    response = client.post("/api/cases", files=[("files", ("a.pdf", b"nope"))])
    assert response.status_code == 422
    assert response.json()["detail"] == "This file is not a PDF."


def test_unknown_case_and_sample(client):
    assert client.get("/api/cases/nope/report.xlsx").status_code == 404
    assert client.post("/api/samples/nope").status_code == 404
