"""Admin authentication + campus knowledge base (upload, index, verify, replace, delete, search).

Embeddings use the TEST-ONLY HashEmbedder from conftest.py (no model download). ChromaDB
is real (a temporary on-disk collection). Gemini is never called."""
import os
from pathlib import Path

import pymupdf as fitz
import pytest

from app.services.knowledge.chunking import chunk_pages
from app.services.knowledge.extract import PageText
from app.services.knowledge.vector_store import get_vector_store

SCHOLARSHIP = (b"Scholarship Section - EWS Scholarship 2026\n\n"
               b"Completed EWS scholarship forms must be submitted to the Scholarship Section, Room 12, "
               b"Administrative Building, between 10 am and 4 pm on working days.\n\n"
               b"The last date for submitting the scholarship form is 30 September 2026.")


def make_pdf(pages: list[str]) -> bytes:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def upload(client, headers, data, name="doc.txt", title="Test doc", **meta):
    return client.post("/api/admin/documents", headers=headers, files={"file": (name, data, "application/octet-stream")},
                       data={"title": title, "category": meta.pop("category", "scholarship"), **meta})


def doc_files():
    return {p.name for p in Path(os.environ["DOCUMENT_DIR"]).glob("*")}


# ------------------------------------------------------------------ auth
def test_login_and_admin_protection(anon, client, admin_headers):
    assert anon.post("/api/auth/login", json={"email": "admin@test.local", "password": "wrong-password"}).status_code == 401
    assert client.get("/api/auth/me", headers=admin_headers).json()["role"] == "admin"
    # no token / bad token / tampered token are all rejected by the server
    assert anon.get("/api/admin/documents").status_code == 401
    assert client.get("/api/admin/documents", headers={"Authorization": "Bearer abc.def"}).status_code == 401
    token = admin_headers["Authorization"].split()[1]
    body, sig = token.split(".")
    tampered = {"Authorization": f"Bearer {body[:-2]}xx.{sig}"}
    assert client.get("/api/admin/documents", headers=tampered).status_code == 401
    assert anon.post("/api/admin/reindex-all").status_code == 401


def test_non_admin_user_is_forbidden(client):
    assert client.get("/api/auth/me").json()["role"] == "student"
    assert client.get("/api/admin/documents").status_code == 403


# ------------------------------------------------------------- chunking
def test_chunking_keeps_pages_and_overlap():
    text = "\n\n".join(f"Paragraph {i} " + "word " * 60 for i in range(12))
    chunks = chunk_pages([PageText(4, text)], size=400, overlap=80)
    assert len(chunks) > 3 and all(c.page == 4 for c in chunks)
    assert all(len(c.text) <= 520 for c in chunks)
    rows = chunk_pages([PageText(None, "a: 1; b: 2\nc: 3; d: 4", unit="rows")], size=400)
    assert rows[0].text.startswith("a: 1")


# ------------------------------------------------------- full lifecycle
def test_document_lifecycle_verify_replace_delete(client, admin_headers):
    r = upload(client, admin_headers, SCHOLARSHIP, "scholarship.txt", "EWS Scholarship Notice",
               department="Scholarship Section")
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["status"] == "ingested" and doc["verification_status"] == "pending" and doc["chunk_count"] >= 1
    assert doc["is_official"] is False
    store = get_vector_store()
    assert store.count_for(doc["id"]) == doc["chunk_count"]

    # Pending documents are NOT official: invisible to students and to Visual Q&A retrieval.
    assert client.get("/api/knowledge/documents").json() == []
    assert client.get("/api/knowledge/search", params={"q": "where to submit scholarship form"}).json()["hits"] == []
    # ...but admins can search them for testing.
    admin_hits = client.get("/api/admin/search", headers=admin_headers, params={"q": "scholarship form submit"}).json()["hits"]
    assert admin_hits and admin_hits[0]["is_official"] is False

    r = client.post(f"/api/admin/documents/{doc['id']}/verify", headers=admin_headers, json={"note": "Checked with office"})
    assert r.status_code == 200 and r.json()["is_official"] is True
    hits = client.get("/api/knowledge/search", params={"q": "where do I submit the scholarship form"}).json()["hits"]
    assert hits and hits[0]["document_id"] == doc["id"] and "Room 12" in hits[0]["excerpt"]
    assert [d["id"] for d in client.get("/api/knowledge/documents").json()] == [doc["id"]]

    # Replace: new version is pending; the verified old version keeps serving until the new one is verified.
    new_text = SCHOLARSHIP.replace(b"Room 12", b"Room 21").replace(b"30 September", b"15 October")
    r = client.post(f"/api/admin/documents/{doc['id']}/replace", headers=admin_headers,
                    files={"file": ("scholarship-v2.txt", new_text, "text/plain")}, data={"note": "Room changed"})
    assert r.status_code == 201, r.text
    v2 = r.json()
    assert v2["version"] == 2 and v2["verification_status"] == "pending" and v2["group_id"] == doc["group_id"]
    hits = client.get("/api/knowledge/search", params={"q": "scholarship form submit room"}).json()["hits"]
    assert {h["document_id"] for h in hits} == {doc["id"]}

    client.post(f"/api/admin/documents/{v2['id']}/verify", headers=admin_headers, json={})
    hits = client.get("/api/knowledge/search", params={"q": "scholarship form submit room"}).json()["hits"]
    assert {h["document_id"] for h in hits} == {v2["id"]} and "Room 21" in hits[0]["excerpt"]
    assert store.count_for(doc["id"]) == 0  # old vectors removed
    detail = client.get(f"/api/admin/documents/{v2['id']}", headers=admin_headers).json()
    assert [v["version"] for v in detail["versions"]] == [2, 1]
    assert detail["versions"][1]["verification_status"] == "superseded"
    assert {"verified", "replaced"} <= {h["action"] for h in detail["history"]}

    # Delete all versions: rows, vectors and files go together.
    files_before = doc_files()
    assert client.delete(f"/api/admin/documents/{v2['id']}?all_versions=true", headers=admin_headers).status_code == 204
    assert store.count_for(v2["id"]) == 0 and store.count_for(doc["id"]) == 0
    assert len(files_before - doc_files()) == 2
    assert client.get(f"/api/admin/documents/{v2['id']}", headers=admin_headers).status_code == 404
    assert client.get("/api/knowledge/search", params={"q": "scholarship form"}).json()["hits"] == []


def test_pdf_pages_are_cited(client, admin_headers):
    pdf = make_pdf(["Library rules. Students may borrow four books.",
                    "Central Library timings: Monday to Saturday 8 am to 8 pm."])
    r = upload(client, admin_headers, pdf, "library.pdf", "Library Handbook", category="library")
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["page_count"] == 2 and d["mime_type"] == "application/pdf"
    client.post(f"/api/admin/documents/{d['id']}/verify", headers=admin_headers, json={})
    hits = client.get("/api/knowledge/search", params={"q": "library timings saturday"}).json()["hits"]
    assert hits[0]["page"] == 2
    client.delete(f"/api/admin/documents/{d['id']}", headers=admin_headers)


def test_csv_rows_and_expiry(client, admin_headers):
    csv_data = b"place_name,timings,contact\nCentral Library,8 am - 8 pm,library@example.edu\nCanteen,NOT FOUND,NOT FOUND\n"
    d = upload(client, admin_headers, csv_data, "places.csv", "Campus places", category="facilities",
               expiry_date="2020-01-01", effective_date="2019-01-01").json()
    client.post(f"/api/admin/documents/{d['id']}/verify", headers=admin_headers, json={})
    detail = client.get(f"/api/admin/documents/{d['id']}", headers=admin_headers).json()
    assert detail["is_expired"] is True and detail["is_official"] is False
    assert "place_name: Central Library" in detail["chunks"][0]["text"]
    # expired -> never official evidence
    assert client.get("/api/knowledge/search", params={"q": "central library timings"}).json()["hits"] == []
    client.patch(f"/api/admin/documents/{d['id']}", headers=admin_headers, json={"expiry_date": None})
    assert client.get("/api/knowledge/search", params={"q": "central library timings"}).json()["hits"]
    client.delete(f"/api/admin/documents/{d['id']}", headers=admin_headers)


@pytest.mark.parametrize("name,data,code", [
    ("bad.pdf", b"%PDF-1.7 this is not really a pdf", "corrupted_document"),
    ("image.bin", b"\x89PNG\r\n\x1a\n\x00\x00\x00binary", "unsupported_document_type"),
    ("empty.txt", b"   \n  ", "empty_document"),
    ("big.txt", b"a" * (1024 * 1024 + 10), "file_too_large"),
])
def test_bad_documents_are_rejected_and_leave_nothing(client, admin_headers, name, data, code):
    before = doc_files()
    r = upload(client, admin_headers, data, name)
    assert r.status_code in (413, 415, 422) and r.json()["error"]["code"] == code
    assert doc_files() == before


def test_encrypted_pdf_rejected(client, admin_headers):
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "secret")
    data = doc.tobytes(encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
    r = upload(client, admin_headers, data, "locked.pdf")
    assert r.json()["error"]["code"] == "encrypted_document"


def test_duplicate_file_rejected_and_unverified_cannot_be_used(client, admin_headers):
    d = upload(client, admin_headers, b"Hostel entry closes at 10:30 pm for the boys hostel.", "h.txt", "Hostel rules").json()
    r = upload(client, admin_headers, b"Hostel entry closes at 10:30 pm for the boys hostel.", "h2.txt", "Hostel again")
    assert r.status_code == 409 and r.json()["error"]["code"] == "duplicate_document"
    client.post(f"/api/admin/documents/{d['id']}/reject", headers=admin_headers, json={"note": "unofficial"})
    assert client.get("/api/knowledge/search", params={"q": "hostel entry closes"}).json()["hits"] == []
    assert client.post(f"/api/admin/documents/{d['id']}/frobnicate", headers=admin_headers).status_code == 404
    client.delete(f"/api/admin/documents/{d['id']}", headers=admin_headers)


def test_admin_file_download_requires_admin(client, anon, admin_headers):
    d = upload(client, admin_headers, b"Exam cell is in the Administrative Building.", "exam.txt", "Exam info").json()
    assert anon.get(f"/api/admin/documents/{d['id']}/file").status_code == 401
    assert client.get(f"/api/admin/documents/{d['id']}/file").status_code == 403
    r = client.get(f"/api/admin/documents/{d['id']}/file", headers=admin_headers)
    assert r.status_code == 200 and b"Exam cell" in r.content
    client.delete(f"/api/admin/documents/{d['id']}", headers=admin_headers)


def test_reindex_all(client, admin_headers):
    d = upload(client, admin_headers, b"The canteen is near the main building and serves lunch.", "c.txt", "Canteen").json()
    r = client.post("/api/admin/reindex-all", headers=admin_headers)
    assert r.status_code == 200 and r.json()["failed"] == 0
    assert get_vector_store().count_for(d["id"]) >= 1
    client.delete(f"/api/admin/documents/{d['id']}", headers=admin_headers)
