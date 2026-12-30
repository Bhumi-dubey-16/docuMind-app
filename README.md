# DocuMind

[![tests](https://github.com/Bhumi-dubey-16/docuMind-app/actions/workflows/tests.yml/badge.svg)](https://github.com/Bhumi-dubey-16/docuMind-app/actions/workflows/tests.yml)

Ask questions about your company's documents. DocuMind searches them, answers only from what it finds, names its sources, and says "I don't know" when the documents don't hold the answer. Each company can only search its own documents, and personal details such as emails and phone numbers are hidden in answers.

It grew out of [GoAified](https://github.com/Bhumi-dubey-16/goaified), a smaller HR and IT helper. The sample data is 33 pages of the [GitLab handbook](https://handbook.gitlab.com/).

![DocuMind answering a question about time off](assets/app.png)

## Features

- **Web interface and API.** A one-page interface served by the app itself, on top of a FastAPI backend with generated docs at `/docs`.
- **Streaming answers.** Words appear as they are written. A hold-back filter keeps personal details from slipping out when they are split across pieces.
- **Accounts and separate companies.** Passwords are stored as bcrypt hashes and requests carry a signed token. The company comes from the token, never from the user or the AI, and every search and record lookup is filtered by it. Tests check that one company cannot see another's data, including through the AI.
- **Upload your own documents.** `.md` and `.txt` files are validated, split and indexed in the background, and searchable by your company only.
- **Hybrid search.** Meaning (vector) and keywords (Postgres full-text), merged and then re-ranked by a second model. See the measurements below.
- **Record lookup.** Leave balances, tickets and employee details from a sample database, through a tool server with read-only database access.
- **Safety checks.** Obvious prompt-injection attempts and off-topic questions are refused, and emails, phone numbers and ID numbers are hidden.
- **Rate limits** on login and signup.
- **Docker image** and compose file, and 35 automated tests that run on every push with the AI replaced by fakes.

## How it works

```mermaid
flowchart LR
    Q[Question] --> G{Safety check}
    G -- attack or off topic --> R[Refusal]
    G -- ok --> A[Agent]
    A --> S[Document search]
    A --> D[Employee records]
    S --> A
    D --> A
    A --> H[Hide personal details]
    H --> O[Answer, streamed]
```

Document search has three steps:

1. Retrieve candidates by meaning (vector search) and by keywords (Postgres full-text search).
2. Merge the two ranked lists with reciprocal rank fusion.
3. Re-rank the best candidates with a cross-encoder and keep the top 5.

The agent decides whether to search the documents or look up a record, and its tool calls always carry the company from the login token.

## Search quality

Measured on 55 hand-written questions, each answered by one handbook section.

| Method | Top result correct | Correct in top 5 | MRR | Time per query |
|---|---|---|---|---|
| Vector (starting point) | 28 / 55 | 75% | 0.611 | 19 ms |
| Keyword | 19 / 55 | 67% | 0.503 | 58 ms |
| Hybrid | 30 / 55 | 76% | 0.650 | 69 ms |
| Vector + re-ranking | 32 / 55 | 87% | 0.712 | 90 ms |
| **Hybrid + re-ranking (used)** | **35 / 55** | **89%** | **0.751** | 154 ms |

MRR (mean reciprocal rank) scores how high the correct section appears; 1.0 means always first.

- Re-ranking gave most of the gain, at the cost of slower searches.
- Changing the chunk size (300 to 1000 characters) made little difference.
- A score threshold could not separate answerable from unanswerable questions, so the language model decides when to say "I don't know".

## Tech stack

Python, FastAPI, PostgreSQL with pgvector, Sentence Transformers, LangGraph, Model Context Protocol (MCP), Groq, Docker, pytest, GitHub Actions.

## Getting started

Requirements: Docker, [uv](https://docs.astral.sh/uv/) and a [Groq](https://console.groq.com/) API key.

1. Copy `.env.example` to `.env`, then set the passwords, the API key and `JWT_SECRET`.
2. Start the database and create the tables:

   ```bash
   docker-compose up -d db
   docker-compose exec -T db psql -U documind -v ON_ERROR_STOP=1 < sql/schema.sql
   docker-compose exec -T db psql -U documind -v ON_ERROR_STOP=1 < sql/seed.sql
   docker-compose exec -T db sh -c 'psql -U documind -v ON_ERROR_STOP=1 -v pw="$READONLY_PASSWORD"' < sql/readonly.sql
   ```

3. Download and index the handbook pages:

   ```bash
   uv run fetch_docs.py
   uv run ingest.py
   uv run ingest.py sample_docs/acme "Acme Corp"   # a second company, to check the two stay apart
   ```

4. Start the app, either in Docker or directly:

   ```bash
   docker-compose up -d --build app    # the image is about 2 GB; the first build takes a few minutes
   ```

   ```bash
   uv run uvicorn main:app             # without Docker
   ```

5. Open http://127.0.0.1:8000 for the interface, or http://127.0.0.1:8000/docs for the API.

Create a company with **New company** on the login page (or `POST /signup`). To add a user to an existing company such as the sample one:

```bash
uv run add_user.py GitLab you@example.com
```

Upload a `.md` or `.txt` file (1 MB at most). Its status goes from `uploaded` to `processing` to `ready`, and questions can use it once it is `ready`.

Run the tests (no database or API key needed):

```bash
uv run --with pytest --with httpx python -m pytest -q
```

Measure search quality again:

```bash
uv run python eval/compare.py
```

## Security notes

- Secrets are read from the environment. None are stored in the repository or in the Docker image.
- The tool server runs as a separate process with a read-only database login, and receives only that login's URL.
- Uploaded file names are reduced to a plain name, uploads are size-limited, and answers are shown as plain text in the page, never as HTML.
- Login allows 5 wrong passwords per email and 20 per address in 10 minutes, and signup allows 5 new companies per address per hour.
- Login failures give the same message and take the same time for unknown emails and wrong passwords.

## Running it online

The app is Dockerized, and the database can be hosted: it was run against a free Neon Postgres with pgvector, using the same schema, seed data and chunks as the local one. There is no public deployment. The app loads two search models into memory, and the free container hosts I looked at either charge for Docker apps (Hugging Face Spaces did) or offer too little memory for that. The same image runs on any paid container host.

## Limitations

- Vague questions can get a guessed answer (for example, "who is the manager?").
- Whether a question is on topic is judged by an AI check, so it can be wrong on unusual questions.
- Streaming makes long answers appear sooner, but the first words still wait for the search and any record lookup: about 2 seconds for a simple question and up to 7 seconds when the agent searches several times.
- Rate limits and the restart recovery for unfinished uploads are kept per server process. With several servers they would need a shared store and a job queue.
- Uploads accept only `.md` and `.txt` files, there is no way to delete one yet, and uploaded files live on the server's disk (a volume in the compose file).
- Not load-tested.
- The evaluation set is small and written by one person.

## Credit

The handbook text is written by GitLab and its pages carry a CC BY-SA 4.0 licence badge. A script downloads it; the text is not stored in this repository.
