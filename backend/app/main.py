import logging
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.security import bootstrap_admin
from app.db.session import SessionLocal, init_db
from app.routers import (admin_ops, admin_users, answer_sheets, auth, compare, digest, extract, gemini, health, history,
                         knowledge, me, notes, qa, stats, submissions, texts, uploads)

settings = get_settings()
logging.basicConfig(level=logging.DEBUG if settings.debug else logging.INFO)
logger = logging.getLogger("campuslens")
# Keep third-party HTTP/SDK loggers quiet so request details are never printed.
for noisy in ("httpx", "httpcore", "google_genai", "google.genai"):
    logging.getLogger(noisy).setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    settings.document_path.mkdir(parents=True, exist_ok=True)
    init_db()
    with SessionLocal() as db:
        bootstrap_admin(db, settings)
    logger.info("CampusLens API started (env=%s, gemini_configured=%s)",
                settings.app_env, settings.gemini_configured)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="CampusLens - Visual Q&A, Instant Campus Digest, Campus Dot-Connector, Editable Extracted Text, "
                "Handwritten Notes Reader and AI Answer Sheet Analysis.",
    lifespan=lifespan,
    # The interactive API pages are a development aid.
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,  # the session cookie; safe because only the listed origins are allowed (never "*")
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

register_exception_handlers(app)

# admin_ops and admin_users come before knowledge.admin, whose /documents/{id}/{action} route would catch theirs.
for r in (health.router, auth.router, me.router, admin_users.router, admin_ops.router, stats.router, submissions.router, history.router, uploads.router, gemini.router, qa.router,
          digest.router, compare.router, extract.router, notes.router, texts.router, answer_sheets.router,
          knowledge.public, knowledge.admin):
    app.include_router(r, prefix="/api")


def _foreign_origin(request) -> bool:
    """True when a browser says the request was made by a page of another site."""
    origin = request.headers.get("origin", "").rstrip("/")
    if not origin:  # same-origin GETs, curl, scripts
        return request.headers.get("sec-fetch-site") == "cross-site"
    return origin not in settings.cors_origin_list and urlsplit(origin).netloc != request.headers.get("host", "")


@app.middleware("http")
async def security_headers(request, call_next):
    # Second line of defence against cross-site request forgery (the first is the SameSite=Strict cookie).
    if request.method not in ("GET", "HEAD", "OPTIONS") and _foreign_origin(request):
        response = JSONResponse({"error": {"code": "bad_origin", "details": None, "message":
                                 "This request came from another website and was refused."}}, status_code=403)
    else:
        response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("X-Frame-Options", "DENY")
    return response


@app.get("/", include_in_schema=False)
def root():
    return {"name": settings.app_name, "health": "/api/health"}
