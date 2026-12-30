from contextlib import asynccontextmanager
import threading

from fastapi import Depends, FastAPI
from pydantic import BaseModel
from guardrails import safe_ask
from auth import current_user, router
from documents import router as documents_router
from processing import resume_unfinished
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

class Question(BaseModel):
    question: str

@app.post("/ask")
def ask(body: Question, user: dict = Depends(current_user)):
    start = time.perf_counter()              # start the stopwatch
    answer = safe_ask(body.question, user["company_id"])         # do the work
    seconds = time.perf_counter() - start    # time now minus start time
    log.info("took %.2f seconds",seconds)      # write it down
    return {"answer":answer }
