from contextlib import asynccontextmanager
import threading

from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from guardrails import safe_ask, safe_ask_stream
from auth import current_user, router
from documents import router as documents_router
from processing import resume_unfinished
import json
import logging
import time

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("documind")

@asynccontextmanager
async def lifespan(app):
    # On start-up, finish any uploads a crash left half-done. A thread, so start-up is not delayed.
    threading.Thread(target=resume_unfinished, daemon=True).start()
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(router)    # adds /signup and /login
app.include_router(documents_router)    # adds /upload

@app.get("/", include_in_schema=False)
def home():
    # the one-page interface; it talks to the same endpoints as /docs
    return FileResponse(Path(__file__).parent / "static" / "index.html")

class Question(BaseModel):
    question: str

@app.post("/ask")
def ask(body: Question, user: dict = Depends(current_user)):
    start = time.perf_counter()              # start the stopwatch
    answer = safe_ask(body.question, user["company_id"])         # do the work
    seconds = time.perf_counter() - start    # time now minus start time
    log.info("took %.2f seconds",seconds)      # write it down
    return {"answer":answer }


@app.post("/ask/stream")
def ask_stream(body: Question, user: dict = Depends(current_user)):
    """Like /ask, but the answer arrives in pieces (server-sent events) as it is written."""
    company_id = user["company_id"]   # read before streaming starts

    def events():
        try:
            for piece in safe_ask_stream(body.question, company_id):
                yield f"data: {json.dumps(piece)}\n\n"
        except Exception:
            log.exception("streaming answer failed")
            yield f"event: problem\ndata: {json.dumps('Something went wrong. Please try again.')}\n\n"
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
