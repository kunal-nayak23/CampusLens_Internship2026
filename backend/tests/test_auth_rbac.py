"""Accounts, sessions, roles and record ownership.

Written together with the account system but NOT YET RUN: execution belongs to the testing phase
(see IMPLEMENTATION_REPORT.md)."""
import itertools

import pytest
from fastapi.testclient import TestClient

from app.core.rate_limit import auth_rate_limiter
from app.main import app
from tests.conftest import ADMIN_PASSWORD, STUDENT_PASSWORD, make_image, register_student

_n = itertools.count(1)


@pytest.fixture(autouse=True)
def _fresh_limits():
    auth_rate_limiter.reset()
    yield
    auth_rate_limiter.reset()


@pytest.fixture
def email():
    return f"person{next(_n)}@test.local"


def login(email, password, portal=None):
    c = TestClient(app)
    return c, c.post("/api/auth/login", json={"email": email, "password": password, "portal": portal})


def code(r):
    return r.json()["error"]["code"]


# ------------------------------------------------------------------ registration and sessions
def test_register_signs_in_as_student_with_an_httponly_cookie(anon, email):
    r = anon.post("/api/auth/register", json={"email": email.upper(), "full_name": " Asha  Rao ",
                                              "password": STUDENT_PASSWORD, "department": "CSE"})
    assert r.status_code == 201, r.text
    assert "token" not in r.json()
    user = r.json()["user"]
    assert user["role"] == "student" and user["email"] == email and user["full_name"] == "Asha Rao"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert anon.get("/api/auth/me").json()["id"] == user["id"]


@pytest.mark.parametrize("extra", [{"role": "admin"}, {"is_active": True}, {"id": 1}])
def test_registration_cannot_choose_a_role(anon, email, extra):
    r = anon.post("/api/auth/register", json={"email": email, "full_name": "Asha Rao",
                                              "password": STUDENT_PASSWORD, **extra})
    assert r.status_code == 422


@pytest.mark.parametrize("password", ["short1", "onlyletterslong", "password123", "1234567890"])
def test_weak_passwords_are_refused(anon, email, password):
    r = anon.post("/api/auth/register", json={"email": email, "full_name": "Asha Rao", "password": password})
    assert r.status_code == 422


def test_duplicate_email_is_refused(anon, email):
    register_student(email)
    r = anon.post("/api/auth/register", json={"email": email, "full_name": "Other", "password": STUDENT_PASSWORD})
    assert r.status_code == 409 and code(r) == "email_taken"


def test_wrong_email_and_wrong_password_look_the_same(email):
    register_student(email)
    _, a = login(email, "wrong-password-1")
    _, b = login("nobody@test.local", "wrong-password-1")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_portals_are_separate(email):
    register_student(email)
    c, r = login(email, STUDENT_PASSWORD, "admin")
    assert r.status_code == 403 and code(r) == "wrong_portal"
    assert c.get("/api/auth/me").status_code == 401  # no session was opened
    assert login("admin@test.local", ADMIN_PASSWORD, "student")[1].status_code == 403
    assert login("admin@test.local", ADMIN_PASSWORD, "admin")[1].status_code == 200


def test_login_is_rate_limited(email):
    register_student(email)
    codes = [login(email, "wrong-password-1")[1].status_code for _ in range(12)]
    assert codes[0] == 401 and codes[-1] == 429
    assert login(email, STUDENT_PASSWORD)[1].status_code == 429


def test_logout_ends_the_session_on_the_server(email):
    c = register_student(email)
    stolen = {"Authorization": f"Bearer {c.cookies.get('campuslens_session')}"}
    assert TestClient(app).get("/api/auth/me", headers=stolen).status_code == 200
    assert c.post("/api/auth/logout").status_code == 200
    assert c.get("/api/auth/me").status_code == 401
    assert TestClient(app).get("/api/auth/me", headers=stolen).status_code == 401


def test_password_change_signs_out_other_devices(email):
    here = register_student(email)
    there, _ = login(email, STUDENT_PASSWORD)
    new = "green-lantern-river-8"
    assert here.post("/api/me/password", json={"current_password": "nope", "new_password": new}).status_code == 403
    assert here.post("/api/me/password", json={"current_password": STUDENT_PASSWORD, "new_password": new}).status_code == 200
    assert here.get("/api/auth/me").status_code == 200 and there.get("/api/auth/me").status_code == 401
    assert login(email, STUDENT_PASSWORD)[1].status_code == 401 and login(email, new)[1].status_code == 200


def test_requests_from_other_websites_are_refused(client):
    r = client.patch("/api/me", json={"department": "X"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and code(r) == "bad_origin"


# ------------------------------------------------------------------ password reset
def test_reset_link_works_once_and_ends_sessions(anon, admin_headers, email):
    student = register_student(email)
    uid = student.get("/api/auth/me").json()["id"]
    first = anon.post(f"/api/admin/users/{uid}/reset-link", headers=admin_headers).json()["link"]
    link = anon.post(f"/api/admin/users/{uid}/reset-link", headers=admin_headers).json()["link"]
    old, token = first.split("#token=")[1], link.split("#token=")[1]
    new = "silver-mango-orbit-5"
    assert anon.post("/api/auth/reset-password", json={"token": old, "password": new}).status_code == 422
    assert anon.post("/api/auth/reset-password", json={"token": token, "password": "short"}).status_code == 422
    assert anon.post("/api/auth/reset-password", json={"token": token, "password": new}).status_code == 200
    assert anon.post("/api/auth/reset-password", json={"token": token, "password": new}).status_code == 422
    assert student.get("/api/auth/me").status_code == 401
    assert login(email, new)[1].status_code == 200


def test_expired_reset_link_is_refused(anon, admin_headers, email):
    from datetime import timedelta

    from app.core.security import utcnow
    from app.db.session import SessionLocal
    from app.models import PasswordResetToken

    uid = register_student(email).get("/api/auth/me").json()["id"]
    token = anon.post(f"/api/admin/users/{uid}/reset-link", headers=admin_headers).json()["link"].split("#token=")[1]
    with SessionLocal() as db:
        db.query(PasswordResetToken).filter_by(user_id=uid).update({"expires_at": utcnow() - timedelta(minutes=1)})
        db.commit()
    assert anon.post("/api/auth/reset-password", json={"token": token, "password": "silver-mango-5"}).status_code == 422


def test_forgot_password_does_not_reveal_accounts(anon, email):
    register_student(email)
    a = anon.post("/api/auth/forgot-password", json={"email": email})
    b = anon.post("/api/auth/forgot-password", json={"email": "nobody@test.local"})
    assert a.status_code == b.status_code == 200 and a.json() == b.json()


# ------------------------------------------------------------------ roles
ADMIN_GETS = ["/api/admin/overview", "/api/admin/users", "/api/admin/documents", "/api/admin/activity",
              "/api/admin/facts/types", "/api/admin/facts/fees", "/api/admin/conflicts", "/api/admin/search?q=fees",
              "/api/stats", "/api/gemini/status"]
PRIVATE_GETS = ["/api/auth/me", "/api/me/stats", "/api/history", "/api/qa/sessions", "/api/knowledge/documents",
                "/api/knowledge/search?q=fees"]


@pytest.mark.parametrize("path", ADMIN_GETS)
def test_admin_pages_need_an_administrator(anon, client, admin_headers, path):
    assert anon.get(path).status_code == 401
    assert client.get(path).status_code == 403
    assert client.get(path, headers=admin_headers).status_code == 200


@pytest.mark.parametrize("path", PRIVATE_GETS)
def test_private_pages_need_a_session(anon, path):
    assert anon.get(path).status_code == 401


def test_students_cannot_change_role_or_manage_accounts(client):
    me = client.get("/api/auth/me").json()
    for body in ({"role": "admin"}, {"email": "x@test.local"}, {"is_active": False}):
        assert client.patch("/api/me", json=body).status_code == 422
    assert client.patch(f"/api/admin/users/{me['id']}", json={"full_name": "Root"}).status_code == 403
    assert client.post("/api/admin/users/administrators", json={
        "email": "new@test.local", "full_name": "New", "admin_password": STUDENT_PASSWORD}).status_code == 403
    assert client.get("/api/auth/me").json()["role"] == "student"


def test_administrators_cannot_use_the_student_modules(client, admin_headers):
    assert client.post("/api/qa/ask", data={"question": "Hi?"}, headers=admin_headers).status_code == 403


def test_deactivation_signs_out_and_blocks(anon, admin_headers, email):
    student = register_student(email)
    uid = student.get("/api/auth/me").json()["id"]
    url = f"/api/admin/users/{uid}/active"
    assert anon.post(url, json={"active": False, "note": "left"}, headers=admin_headers).json()["is_active"] is False
    assert student.get("/api/auth/me").status_code == 401 and login(email, STUDENT_PASSWORD)[1].status_code == 401
    assert anon.post(url, json={"active": True}, headers=admin_headers).status_code == 200
    assert login(email, STUDENT_PASSWORD)[1].status_code == 200
    log = anon.get("/api/admin/activity?kind=accounts", headers=admin_headers).json()
    assert {"user.deactivate", "user.activate"} <= {a["action"] for a in log if a["target"] == f"users:{uid}"}


def test_administrators_are_protected(anon, admin_headers, email):
    me = anon.get("/api/auth/me", headers=admin_headers).json()
    r = anon.post(f"/api/admin/users/{me['id']}/active", json={"active": False, "admin_password": ADMIN_PASSWORD},
                  headers=admin_headers)
    assert r.status_code == 422 and code(r) == "own_account"
    body = {"email": email, "full_name": "Second Admin", "admin_password": "wrong"}
    assert anon.post("/api/admin/users/administrators", json=body, headers=admin_headers).status_code == 403
    r = anon.post("/api/admin/users/administrators", json={**body, "admin_password": ADMIN_PASSWORD}, headers=admin_headers)
    assert r.status_code == 201
    uid, token = r.json()["user"]["id"], r.json()["link"].split("#token=")[1]
    assert anon.post("/api/auth/reset-password", json={"token": token, "password": "amber-falcon-9-sky"}).status_code == 200
    # once the password is set, another administrator cannot issue a link for this account
    assert anon.post(f"/api/admin/users/{uid}/reset-link", headers=admin_headers).status_code == 403


# ------------------------------------------------------------------ ownership
def test_sharing_gives_administrators_read_only_access(anon, client, admin_headers, email):
    owner, other = register_student(email), client
    h = owner.post("/api/submissions", data={"module": "digest"},
                   files=[("files", ("n.png", make_image("PNG"), "image/png"))]).json()
    url, photo = f"/api/history/{h['id']}", f"/api/uploads/{h['uploads'][0]['id']}/file"
    for path in (url, photo):
        assert anon.get(path).status_code in (401, 404)
        assert other.get(path).status_code == 404
        assert anon.get(path, headers=admin_headers).status_code == 404
    assert other.post(f"{url}/share", json={"shared": True}).status_code == 404
    assert other.delete(url).status_code == 404
    assert owner.post(f"{url}/share", json={"shared": True}).json()["shared_at"]
    assert anon.get(url, headers=admin_headers).status_code == 200
    assert anon.get(photo, headers=admin_headers).status_code == 200
    assert anon.delete(url, headers=admin_headers).status_code == 404
    assert other.get(url).status_code == 404
    owner.post(f"{url}/share", json={"shared": False})
    assert anon.get(url, headers=admin_headers).status_code == 404


def test_earlier_records_are_claimed_once_by_browser_id(email):
    from app.db.session import SessionLocal
    from app.models import ProcessingHistory

    browser = {"X-Client-Id": f"old-browser-{email.split('@')[0]}-0001"}
    with SessionLocal() as db:
        db.add(ProcessingHistory(module="digest", status="completed", note="old", client_id=browser["X-Client-Id"]))
        db.commit()
    first, second = register_student(email), register_student(f"b.{email}")
    assert first.get("/api/me/earlier-records").json() == {"count": 0}
    assert first.get("/api/me/earlier-records", headers=browser).json() == {"count": 1}
    assert first.post("/api/me/earlier-records/claim", headers=browser).json() == {"claimed": 1}
    assert second.post("/api/me/earlier-records/claim", headers=browser).json() == {"claimed": 0}
    assert first.get("/api/history").json()["total"] == 1 and second.get("/api/history").json()["total"] == 0


# ------------------------------------------------------------------ campus facts
def test_facts_need_a_source_and_a_review(client, anon, admin_headers):
    types = {t["key"]: t for t in anon.get("/api/admin/facts/types", headers=admin_headers).json()}
    assert "fees" in types
    body = {"programme": "B.Tech Test", "total": "1000"}
    row = anon.post("/api/admin/facts/fees", json=body, headers=admin_headers).json()
    assert row["verification_status"] == "pending"
    url = f"/api/admin/facts/fees/{row['id']}"
    r = anon.post(f"{url}/verify", headers=admin_headers)
    assert r.status_code == 422 and code(r) == "no_source"
    anon.patch(url, json={"source_url": "https://college.example/fees"}, headers=admin_headers)
    assert anon.post(f"{url}/verify", headers=admin_headers).json()["verification_status"] == "verified"
    assert anon.patch(url, json={"total": "1200"}, headers=admin_headers).json()["verification_status"] == "pending"
    assert client.post(f"{url}/verify").status_code == 403
    assert anon.delete(url, headers=admin_headers).status_code == 204


# ------------------------------------------------------------------ migrations
def test_old_database_is_upgraded_without_losing_rows(tmp_path):
    """Builds the previous release's schema, adds a row, and upgrades it."""
    import sqlalchemy as sa
    from alembic import command
    from alembic.config import Config

    from app.core.config import BACKEND_DIR

    url = f"sqlite:///{(tmp_path / 'old.db').as_posix()}"
    engine = sa.create_engine(url)
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0001")
        conn.execute(sa.text("INSERT INTO processing_history (module, status, note, created_at) "
                             "VALUES ('digest', 'completed', 'keep me', '2026-01-01 00:00:00')"))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
        assert conn.execute(sa.text("SELECT note, user_id FROM processing_history")).one() == ("keep me", None)
