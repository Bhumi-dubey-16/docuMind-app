FROM python:3.14-slim

# uv installs the exact versions in uv.lock
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

WORKDIR /app

# Install the libraries first: this layer is reused unless pyproject.toml or uv.lock change
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Download the two search models now, so the first question is not slow
ENV HF_HOME=/opt/models
RUN /app/.venv/bin/python -c "from sentence_transformers import CrossEncoder, SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2'); CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')"

COPY . .

# Run as a normal user, not root. No password or key is stored in this image.
RUN useradd --create-home app && mkdir -p /app/uploads && chown app /app/uploads
USER app

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
CMD uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
