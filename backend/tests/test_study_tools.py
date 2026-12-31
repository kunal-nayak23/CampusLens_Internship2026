"""Study tools (3.0): marks arithmetic, roles, ownership and editable text.

Written with the features but NOT YET RUN: execution belongs to Phase 2 testing (see IMPLEMENTATION_REPORT.md).
These tests need no Gemini key: AI steps are covered only where no model call is needed."""
import itertools

import pytest
from fastapi.testclient import TestClient

from app.core.rate_limit import auth_rate_limiter
from app.main import app
from app.services.textwork.answers import marks
from tests.conftest import ADMIN_PASSWORD, register_student

_n = itertools.count(1)


@pytest.fixture(autouse=True)
def _fresh_limits():
    auth_rate_limiter.reset()
    yield
    auth_rate_limiter.reset()


# ----------------------------------------------------------------------------- marks arithmetic
@pytest.mark.parametrize("raw,expected", [("5", 5.0), ("[2]", 2.0), ("2.5 marks", 2.5), ("Max. Marks: 50", 50.0),
                                          ("", None), ("marks", None), ("0", None), ("½", None), ("1½", 1.5)])
def test_parse_marks(raw, expected):
    assert marks.parse_marks(raw) == expected


@pytest.mark.parametrize("value,mx,expected,changed", [(3.2, 5, 3.0, True), (3.5, 5, 3.5, False), (7, 5, 5.0, True),
                                                       (-1, 5, 0.0, True), (2, None, None, False), (None, 4, None, False)])
def test_ai_suggestions_are_clamped_and_rounded(value, mx, expected, changed):
    assert marks.clamp_suggestion(value, mx) == (expected, changed)


def test_totals_use_the_paper_total_when_given():
    t = marks.totals([4, 3.5, None], [5, 5, 5], None)
    assert t["total"] == 7.5 and t["max_total"] == 15 and t["percentage"] == 50.0 and not t["complete"]
    t = marks.totals([4, 3.5, 5], [5, 5, 5], 10)  # "attempt any two"
    assert t["max_total"] == 10 and t["over_total"]


@pytest.mark.parametrize("a,b", [("Q.2 (a)", "2a"), ("Question 2a", "2a"), ("2(a)", "2a"), ("Q2(a)", "2a"), ("No. 4", "4")])
def test_question_numbers_are_normalised(a, b):
    assert marks.norm_number(a) == b


def test_teacher_marks_are_checked():
    from app.core.errors import AppError
    assert marks.check_teacher_marks(2.25, 5, "1") == 2.25
    for bad in (-1, 6, 2.1):
        with pytest.raises(AppError):
            marks.check_teacher_marks(bad, 5, "1")


# ----------------------------------------------------------------------------- roles
def _admin():
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": "admin@test.local", "password": ADMIN_PASSWORD}).status_code == 200
    return c


def test_only_an_administrator_creates_teachers(running_app):
    student = register_student(f"s{next(_n)}@test.local")
    body = {"email": f"t{next(_n)}@test.local", "full_name": "A Teacher", "admin_password": ADMIN_PASSWORD}
    assert student.post("/api/admin/users/teachers", json=body).status_code == 403
    admin = _admin()
    assert admin.post("/api/admin/users/teachers", json={**body, "admin_password": "wrong"}).status_code == 403
    r = admin.post("/api/admin/users/teachers", json=body)
    assert r.status_code == 201 and r.json()["user"]["role"] == "teacher" and "link" in r.json()
    listed = admin.get("/api/admin/users", params={"role": "teacher"}).json()["items"]
    assert any(u["email"] == body["email"] for u in listed)
    students = admin.get("/api/admin/users", params={"role": "student", "limit": 100}).json()["items"]
    assert all(u["role"] != "teacher" for u in students)


def test_registration_cannot_create_a_teacher(anon):
    r = anon.post("/api/auth/register", json={"email": f"x{next(_n)}@test.local", "full_name": "X Y",
                                              "password": "purple-kettle-window-3", "role": "teacher"})
    assert r.status_code == 422


def test_students_cannot_use_review_endpoints(running_app):
    student = register_student(f"s{next(_n)}@test.local")
    assert student.get("/api/answer-sheets/review/queue").status_code == 403
    assert student.put("/api/answer-sheets/1/review", json={"items": []}).status_code == 403
    assert student.post("/api/answer-sheets/1/approve", json={}).status_code == 403


def test_administrators_cannot_use_the_study_tools(running_app):
    admin = _admin()
    assert admin.get("/api/answer-sheets").status_code == 403
    assert admin.get("/api/answer-sheets/review/queue").status_code == 200  # but they can review


@pytest.mark.parametrize("method,path", [("get", "/api/answer-sheets"), ("post", "/api/notes/1/ask"),
                                         ("get", "/api/texts/1"), ("post", "/api/extract")])
def test_new_endpoints_need_a_session(anon, method, path):
    assert getattr(anon, method)(path).status_code == 401


def test_unknown_evaluation_is_404(running_app):
    student = register_student(f"s{next(_n)}@test.local")
    assert student.get("/api/answer-sheets/999999").status_code == 404


# ----------------------------------------------------------------------------- editable text (no AI needed)
def _extract_txt(c, text="Line one\nLine two"):
    r = c.post("/api/extract", files={"files": ("note.txt", text.encode(), "text/plain")}, data={"title": "My note"})
    assert r.status_code == 201, r.text
    return r.json()


def test_text_document_is_extracted_and_corrections_keep_the_original(running_app):
    c = register_student(f"s{next(_n)}@test.local")
    h = _extract_txt(c)
    assert h["status"] == "completed" and h["result"]["original_text"] == "Line one\nLine two"
    s = c.get(f"/api/texts/{h['id']}").json()
    assert s["current"] == s["original"] and not s["edited"]
    s = c.put(f"/api/texts/{h['id']}", json={"text": "Line 1\nLine 2", "base_revision_id": None}).json()
    assert s["current"] == "Line 1\nLine 2" and s["original"] == "Line one\nLine two" and s["edited"]
    # a stale base revision is refused instead of overwriting
    assert c.put(f"/api/texts/{h['id']}", json={"text": "x", "base_revision_id": None}).status_code == 409
    s = c.post(f"/api/texts/{h['id']}/restore-original").json()
    assert s["current"] == s["original"] and len(s["revisions"]) == 2
    r = c.get(f"/api/texts/{h['id']}/export", params={"version": "original", "format": "txt"})
    assert r.status_code == 200 and r.text == "Line one\nLine two" and "attachment" in r.headers["content-disposition"]


def test_other_students_cannot_read_or_edit_the_text(running_app):
    owner = register_student(f"s{next(_n)}@test.local")
    other = register_student(f"s{next(_n)}@test.local")
    h = _extract_txt(owner)
    assert other.get(f"/api/texts/{h['id']}").status_code == 404
    assert other.put(f"/api/texts/{h['id']}", json={"text": "hacked", "base_revision_id": None}).status_code == 404
    assert other.get(f"/api/history/{h['id']}").status_code == 404
    file_id = h["uploads"][0]["id"]
    assert other.get(f"/api/uploads/{file_id}/file").status_code == 404
    assert owner.get(f"/api/uploads/{file_id}/file").headers["content-disposition"].startswith("attachment")


def test_unsupported_documents_are_refused(running_app):
    c = register_student(f"s{next(_n)}@test.local")
    r = c.post("/api/extract", files={"files": ("x.exe", b"MZ\x00\x00binary", "application/octet-stream")})
    assert r.status_code in (415, 422)
