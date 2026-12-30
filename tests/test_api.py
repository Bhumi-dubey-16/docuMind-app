from fastapi.testclient import TestClient

import guardrails
from main import app

client = TestClient(app)


def test_ask_gives_answer(monkeypatch):
    monkeypatch.setattr(guardrails, "ai_check", lambda text: "ok")
    monkeypatch.setattr(guardrails, "run_agent", lambda question, company_id: "Fake answer")

    response = client.post("/ask", json={"question": "How do I enter PTO?"})

    assert response.json() == {"answer": "Fake answer"}
def test_off_topic_is_refused(monkeypatch):
    monkeypatch.setattr(guardrails, "ai_check", lambda text:"off_topic")
    

    response = client.post("/ask", json={"question": "Who won the World Cup?"})

    assert response.json() == {"answer": guardrails.REFUSE_OFF_TOPIC}
def test_hiding_number(monkeypatch):
    monkeypatch.setattr(guardrails, "ai_check", lambda text:"ok")
    monkeypatch.setattr(guardrails, "run_agent", lambda question, company_id: "call 7896783846")
    

    response = client.post("/ask", json={"question": "call 7896783846 "})

    assert response.json() == {"answer": "call [hidden]"}

def test_ask_stream_sends_pieces_then_done(monkeypatch):
    import main
    monkeypatch.setattr(main, "safe_ask_stream", lambda question, company_id: iter(["Hello ", "world"]))
    response = client.post("/ask/stream", json={"question": "hi"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert 'data: "Hello "' in response.text and 'data: "world"' in response.text
    assert response.text.rstrip().endswith("event: done\ndata: {}")


def test_ask_stream_needs_login():
    from main import app
    app.dependency_overrides.clear()
    assert client.post("/ask/stream", json={"question": "hi"}).status_code == 401
