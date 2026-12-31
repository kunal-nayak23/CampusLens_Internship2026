import os
import tempfile

# Isolate tests: temp database + temp upload folder (must be set before app import).
_tmp = tempfile.mkdtemp(prefix="campuslens_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["MAX_UPLOAD_MB"] = "1"
os.environ["DOCUMENT_DIR"] = f"{_tmp}/documents"
os.environ["CHROMA_DIR"] = f"{_tmp}/chroma"
os.environ["MAX_DOCUMENT_MB"] = "1"
os.environ["SECRET_KEY"] = "test-secret-not-for-production"
os.environ["ADMIN_EMAIL"] = "admin@test.local"
ADMIN_PASSWORD = "correct-horse-battery-7"   # used only by this temporary test database
STUDENT_PASSWORD = "purple-kettle-window-3"
os.environ["ADMIN_PASSWORD"] = ADMIN_PASSWORD
os.environ["APP_ENV"] = "development"
os.environ["REGISTRATION_ENABLED"] = "true"
os.environ["REGISTRATION_EMAIL_DOMAINS"] = ""
os.environ["REGISTER_LIMIT_PER_HOUR"] = "0"    # disabled; tested explicitly in test_auth_rbac.py
os.environ["SMTP_HOST"] = ""
os.environ["GEMINI_API_KEY"] = ""          # offline tests never call Google
os.environ["OCR_SCANNED_PDFS"] = "false"
os.environ["RATE_LIMIT_AI_PER_MINUTE"] = "0"  # disabled globally for tests; tested explicitly in test_rag_pipeline_full.py

from io import BytesIO  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

import hashlib  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402

import app.services.knowledge.embeddings as _emb  # noqa: E402
import app.services.knowledge.service as _kb  # noqa: E402
from app.main import app  # noqa: E402


class HashEmbedder:
    """TEST ONLY: deterministic bag-of-words vectors so retrieval can be tested offline
    without downloading a model. Texts sharing words get similar vectors."""

    name = "test-hash"
    DIM = 256

    def _vec(self, text):
        v = [0.0] * self.DIM
        for w in re.findall(r"[a-z0-9]{3,}", text.lower()):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % self.DIM] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def embed_documents(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return self._vec(text)


_EMBEDDER = HashEmbedder()
_emb.get_embedder = lambda: _EMBEDDER
_kb.get_embedder = lambda: _EMBEDDER


def register_student(email: str, name: str = "Test Student") -> TestClient:
    """A separate browser (own cookies) signed in as a new student."""
    c = TestClient(app)
    r = c.post("/api/auth/register", json={"email": email, "full_name": name, "password": STUDENT_PASSWORD})
    assert r.status_code == 201, r.text
    return c


@pytest.fixture(scope="session")
def running_app():
    with TestClient(app) as c:  # runs startup: migrations and the first administrator
        yield c


@pytest.fixture(scope="session")
def client(running_app):
    """Signed in as a student: the three modules need an account."""
    return register_student("learner@test.local")


@pytest.fixture
def anon(running_app):
    """A browser without a session."""
    return TestClient(app)


@pytest.fixture(scope="session")
def admin_headers(running_app):
    """Administrator session sent as a Bearer token, which takes priority over the student's cookie."""
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": "admin@test.local", "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {c.cookies.get('campuslens_session')}"}


def make_image(fmt="PNG", size=(64, 48), color=(30, 90, 200)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", size, color).save(buf, format=fmt)
    return buf.getvalue()


@pytest.fixture
def png():
    return make_image("PNG")
