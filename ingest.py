import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from pgvector.psycopg import register_vector
from sentence_transformers import SentenceTransformer

from chunking import split_long, split_sections

load_dotenv()
model = SentenceTransformer("all-MiniLM-L6-v2")

# Usage: uv run ingest.py [folder] [company name]. Without a company name, the chunks go to company 1.
folder = Path(sys.argv[1] if len(sys.argv) > 1 else "docs")
company_name = sys.argv[2] if len(sys.argv) > 2 else None

with psycopg.connect(os.getenv("DATABASE_URL")) as conn:
    register_vector(conn)
    company_id = 1
    if company_name:
        row = conn.execute("SELECT company_id FROM companies WHERE name = %s", (company_name,)).fetchone()
        if row is None:
            sys.exit(f"No company called {company_name}")
        company_id = row[0]
    total = 0
    for path in sorted(folder.glob("*.md")):
        conn.execute("DELETE FROM chunks WHERE doc = %s AND company_id = %s", (path.stem, company_id))
        count = 0
        for section, content in split_sections(path.read_text(encoding="utf-8")):
            for piece in split_long(content):
                embedding = model.encode(f"{path.stem}: {section}\n{piece}")
                conn.execute(
                    "INSERT INTO chunks (doc, section, content, embedding, company_id) VALUES (%s, %s, %s, %s, %s)",
                    (path.stem, section, piece, embedding, company_id),
                )
                count += 1
        total += count
        print(f"{count:>4} chunks  {path.stem}")

print(f"Saved {total} chunks")
