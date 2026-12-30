"""Receives uploaded documents and records them."""
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile

from auth import connect, current_user
from processing import process_document

router = APIRouter()
MAX_BYTES = 1_000_000  # 1 MB
UPLOAD_FOLDER = Path("uploads")


@router.post("/upload", status_code=202)
def upload(file: UploadFile, background: BackgroundTasks, user: dict = Depends(current_user)):
    name = Path(file.filename or "").name[:200]  # last part only, so "../../.env" becomes ".env"

    # 1. type check
    if not name.lower().endswith((".md", ".txt")):
        raise HTTPException(400, "Only .md and .txt files are accepted")

    # 2. size check: read one byte more than allowed, so we never load a huge file
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File is too large (1 MB at most)")

    # 3. it must be text
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(400, "The file is not readable text")
    if not text.strip():
        raise HTTPException(400, "The file is empty")

    # 4. write the row, and get its number back. The company comes from the token.
    with connect() as conn:
        document_id = conn.execute(
            "INSERT INTO documents (company_id, filename) VALUES (%s, %s) RETURNING document_id",
            (user["company_id"], name),
        ).fetchone()[0]

    # 5. save the text under the NUMBER, never the user's file name
    UPLOAD_FOLDER.mkdir(exist_ok=True)
    (UPLOAD_FOLDER / f"{document_id}.txt").write_text(text, encoding="utf-8")

    # 6. make it searchable AFTER the answer has gone back, so the user does not wait
    background.add_task(process_document, document_id, user["company_id"])

    return {"document_id": document_id, "status": "uploaded"}


@router.get("/documents")
def list_documents(user: dict = Depends(current_user)):
    """The asking company's uploads and where each one is up to."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT document_id, filename, status FROM documents "
            "WHERE company_id = %s ORDER BY document_id",
            (user["company_id"],),
        ).fetchall()
    return [{"document_id": r[0], "filename": r[1], "status": r[2]} for r in rows]
