import pytest

pytest.importorskip("psycopg")
pytest.importorskip("sentence_transformers")  # GitHub does not install it, so skip there

from fastapi.testclient import TestClient

import processing
from auth import connect, current_user
from main import app

try:
    connect().close()
except Exception:
    pytest.skip("no database here", allow_module_level=True)

client = TestClient(app)


@pytest.fixture
def make_document():
    """Adds a document row for a company, and removes it (and its chunks) afterwards."""
    ids = []

    def make(company_id, filename, status="uploaded"):
        with connect() as conn:
            document_id = conn.execute(
                "INSERT INTO documents (company_id, filename, status) VALUES (%s, %s, %s) RETURNING document_id",
                (company_id, filename, status),
            ).fetchone()[0]
        ids.append(document_id)
        return document_id

    yield make
    with connect() as conn:
        conn.execute("DELETE FROM documents WHERE document_id = ANY(%s)", (ids,))
    for document_id in ids:
        (processing.UPLOAD_FOLDER / f"{document_id}.txt").unlink(missing_ok=True)


def log_in_as(company_id):
    app.dependency_overrides[current_user] = lambda: {"user_id": 1, "company_id": company_id}


def test_company_2_cannot_see_company_1_documents(make_document):
    make_document(1, "secret-plan-company-1.md")
    log_in_as(2)

    names = [d["filename"] for d in client.get("/documents").json()]

    assert "secret-plan-company-1.md" not in names


def test_company_1_can_see_its_own_documents(make_document):
    make_document(1, "secret-plan-company-1.md")
    log_in_as(1)

    names = [d["filename"] for d in client.get("/documents").json()]

    assert "secret-plan-company-1.md" in names


def status_of(document_id):
    with connect() as conn:
        return conn.execute("SELECT status FROM documents WHERE document_id = %s", (document_id,)).fetchone()[0]


def test_restart_finishes_a_document_left_processing(make_document):
    document_id = make_document(1, "left-behind.md", status="processing")  # as if the server crashed
    processing.UPLOAD_FOLDER.mkdir(exist_ok=True)
    (processing.UPLOAD_FOLDER / f"{document_id}.txt").write_text("## Tea\n\nTea is served at four.", encoding="utf-8")

    processing.resume_unfinished()

    assert status_of(document_id) == "ready"


def test_restart_marks_a_document_with_no_file_as_failed(make_document):
    document_id = make_document(1, "no-file.md", status="processing")

    processing.resume_unfinished()

    assert status_of(document_id) == "failed"
