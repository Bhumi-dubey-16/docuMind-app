"""Turns an uploaded file into searchable chunks. Runs in the background after /upload."""
import logging
from pathlib import Path

from auth import connect
from chunking import split_long, split_sections

log = logging.getLogger("documind")
UPLOAD_FOLDER = Path("uploads")


def set_status(document_id, status):
    with connect() as conn:
        conn.execute("UPDATE documents SET status = %s WHERE document_id = %s", (status, document_id))


def process_document(document_id, company_id):
    """uploaded -> processing -> ready, or failed if anything goes wrong."""
    try:
        # Imported here, so the models load only when a file is really processed
        from retrieval import connect as connect_with_vectors, model

        set_status(document_id, "processing")

        with connect() as conn:
            row = conn.execute(
                "SELECT filename FROM documents WHERE document_id = %s AND company_id = %s",
                (document_id, company_id),
            ).fetchone()
        if row is None:
            raise ValueError("document not found for this company")
        name = Path(row[0]).stem
        text = (UPLOAD_FOLDER / f"{document_id}.txt").read_text(encoding="utf-8")

        # Slow part first, with no database connection held open
        chunks = []
        for section, content in split_sections(text):
            for piece in split_long(content):
                chunks.append((section, piece, model.encode(f"{name}: {section}\n{piece}")))
        if not chunks:
            raise ValueError("no text found in the file")

        # One transaction: all the chunks and the "ready" status are saved together, or none
        with connect_with_vectors() as conn:
            for section, piece, embedding in chunks:
                conn.execute(
                    "INSERT INTO chunks (doc, section, content, embedding, company_id, document_id) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (name, section, piece, embedding, company_id, document_id),
                )
            conn.execute("UPDATE documents SET status = 'ready' WHERE document_id = %s", (document_id,))
        log.info("document %s ready with %s chunks", document_id, len(chunks))
    except Exception:
        log.exception("document %s failed", document_id)
        set_status(document_id, "failed")


def resume_unfinished():
    """Run at start-up: finish uploads that a crash or restart left half-done.

    The file is still in uploads/, and process_document saves everything in one
    transaction, so running it again is safe. Only right for a single server.
    """
    try:
        with connect() as conn:
            waiting = conn.execute(
                "SELECT document_id, company_id FROM documents "
                "WHERE status IN ('uploaded', 'processing') ORDER BY document_id"
            ).fetchall()
        for document_id, company_id in waiting:
            log.info("resuming document %s", document_id)
            process_document(document_id, company_id)
    except Exception:
        log.exception("could not resume unfinished documents")
