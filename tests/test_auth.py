from fastapi.testclient import TestClient

import auth
from auth import check_password, current_user, hash_password, make_token
from ratelimit import Limiter
from main import app

client = TestClient(app)


def ask(headers):
    app.dependency_overrides.clear()  # use the real login check here
    return client.post("/ask", json={"question": "How do I enter PTO?"}, headers=headers)


def test_ask_without_token_is_refused():
    assert ask({}).status_code == 401


def test_ask_with_made_up_token_is_refused():
    assert ask({"Authorization": "Bearer not-a-real-token"}).status_code == 401


def test_real_token_carries_the_company():
    token = make_token(user_id=7, company_id=2)
    credentials = type("Credentials", (), {"credentials": token})
    assert current_user(credentials) == {"user_id": 7, "company_id": 2}


def test_password_is_not_stored_as_typed():
    stored = hash_password("correct horse")
    assert "correct horse" not in stored
    assert check_password("correct horse", stored)
    assert not check_password("wrong horse", stored)


def test_limiter_blocks_after_max_and_forgets_after_window():
    now = [0]
    limiter = Limiter(3, 60, clock=lambda: now[0])
    for _ in range(3):
        assert not limiter.blocked("a")
        limiter.add("a")
    assert limiter.blocked("a")
    assert not limiter.blocked("someone else")
    now[0] = 61
    assert not limiter.blocked("a")


def test_login_is_refused_after_too_many_failures(monkeypatch):
    app.dependency_overrides.clear()
    fresh = Limiter(5, 600)
    monkeypatch.setattr(auth, "failed_by_email", fresh)
    for _ in range(5):
        fresh.add("guess@x.com")
    # blocked before the database is even touched
    response = client.post("/login", json={"email": "guess@x.com", "password": "whatever1"})
    assert response.status_code == 429


def test_signup_is_refused_after_too_many_new_companies(monkeypatch):
    fresh = Limiter(5, 3600)
    monkeypatch.setattr(auth, "signups_by_ip", fresh)
    for _ in range(5):
        fresh.add("testclient")
    body = {"company": "Spam Co", "email": "spam@x.com", "password": "testing12345"}
    assert client.post("/signup", json=body).status_code == 429
