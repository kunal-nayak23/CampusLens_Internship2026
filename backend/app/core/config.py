"""Central configuration, loaded from environment variables / backend/.env."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]

# Image formats we accept (detected from the file content, not the file name).
ALLOWED_IMAGE_FORMATS: dict[str, tuple[str, str]] = {
    # Pillow format -> (mime type, extension)
    "JPEG": ("image/jpeg", ".jpg"),
    "PNG": ("image/png", ".png"),
    "WEBP": ("image/webp", ".webp"),
}
ALLOWED_MIME_TYPES = [mime for mime, _ in ALLOWED_IMAGE_FORMATS.values()]
MAX_IMAGE_PIXELS = 50_000_000  # decompression-bomb guard


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8-sig", extra="ignore"
    )

    app_name: str = "CampusLens API"
    app_version: str = "3.0.0"
    app_env: str = "development"
    debug: bool = False

    database_url: str = "sqlite:///./data/campuslens.db"
    upload_dir: str = "./data/uploads"
    max_upload_mb: int = 10
    max_files_per_request: int = 8

    # Address people type in the browser; used to build password-reset links.
    public_app_url: str = "http://localhost:5173"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # --- Google Gemini (server-side only; the key never reaches the browser) ---
    gemini_api_key: str = ""
    # Verified against the official Gemini API model page on 2026-12-07
    # (stable, image + text input, structured outputs). Change via GEMINI_MODEL.
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_models: str = "gemini-3.6-flash,gemini-3.5-flash,gemini-3.1-flash-lite"
    # "interactions" = Google's current recommended API (default since June 2026).
    # "generate_content" = the older, still fully supported API (fallback switch).
    gemini_api_mode: str = "interactions"
    gemini_timeout_seconds: float = 90.0  # max wait for ONE attempt (whole call, wall-clock)
    gemini_preflight: bool = True  # quick reachability check so network problems fail in seconds, not minutes
    gemini_max_output_tokens: int = 8192  # thinking tokens count against this budget
    # low | medium | high. ("minimal" is rejected by gemini-3.8-flash.) Empty = model default.
    gemini_thinking_level: str = "low"
    gemini_image_model: str = "gemini-2.5-flash-image"  # optional AI-generated scene illustrations (Dot-Connector)
    gemini_max_retries: int = 2  # extra attempts for transient errors (429/5xx/timeouts)

    # --- Which campus this deployment serves (shapes answers and the UI) ---
    campus_name: str = ""          # e.g. "Shri Ramdeobaba College of Engineering and Management / RBU, Nagpur"
    campus_short_name: str = ""    # e.g. "RBU"
    campus_website: str = ""       # official site, suggested when verified information is missing

    # --- Campus knowledge base (RAG) ---
    document_dir: str = "./data/documents"      # uploaded campus documents (never served publicly)
    chroma_dir: str = "./data/chroma"           # ChromaDB persistent vector store
    max_document_mb: int = 20
    # local  = ChromaDB's built-in all-MiniLM-L6-v2 ONNX model (runs on this computer, no API cost)
    # gemini = Gemini embedding model (needs GEMINI_API_KEY; better multilingual retrieval)
    embedding_provider: str = "local"
    gemini_embedding_model: str = "gemini-embedding-001"
    rag_top_k: int = 5
    # cosine distance above which a retrieved chunk is treated as "not relevant" (0 = identical, 2 = opposite)
    rag_max_distance: float = 0.75
    rag_dense_weight: float = 0.6
    rag_keyword_weight: float = 0.4
    chunk_chars: int = 900
    chunk_overlap: int = 150
    ocr_scanned_pdfs: bool = True                # use Gemini to transcribe PDF pages that have no text layer
    ocr_max_pages: int = 15

    # --- Rate limiting (per client per minute on AI endpoints; 0 disables) ---
    rate_limit_ai_per_minute: int = 30

    # --- Accounts and sessions ---
    # Secret used to sign session tokens. Empty = a random secret is generated once and kept in data/.secret_key
    secret_key: str = ""
    token_ttl_hours: int = 12
    # true = the session cookie is sent over HTTPS only. Always on when APP_ENV=production.
    cookie_secure: bool = False
    # Use the X-Forwarded-For header for rate limits. Turn on ONLY behind a reverse proxy that sets it itself.
    trust_proxy_headers: bool = False
    registration_enabled: bool = True
    # Comma-separated. Empty = any email address may register; e.g. "college.edu" limits it to that domain.
    registration_email_domains: str = ""
    register_limit_per_hour: int = 20         # per network address
    login_max_failures: int = 8               # per address + email, per 10 minutes
    password_reset_ttl_minutes: int = 30
    # Outgoing email for password resets. Empty SMTP_HOST = no email; administrators can issue links instead.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True
    # Optional: create this admin on startup if no admin exists (password min 10 chars). Prefer scripts/create_admin.py.
    admin_email: str = ""
    admin_password: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        # "*" is dropped on purpose: session cookies must never be usable from arbitrary sites.
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip() and o.strip() != "*"]

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() in ("production", "prod")

    @property
    def use_secure_cookie(self) -> bool:
        return self.cookie_secure or self.is_production

    @property
    def registration_domain_list(self) -> list[str]:
        return [d.strip().lower().lstrip("@") for d in self.registration_email_domains.split(",") if d.strip()]

    @property
    def email_configured(self) -> bool:
        return bool(self.smtp_host.strip() and self.smtp_from.strip())

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def upload_path(self) -> Path:
        p = Path(self.upload_dir)
        return p if p.is_absolute() else (BACKEND_DIR / p).resolve()

    def _resolve(self, value: str) -> Path:
        p = Path(value)
        return p if p.is_absolute() else (BACKEND_DIR / p).resolve()

    @property
    def document_path(self) -> Path:
        return self._resolve(self.document_dir)

    @property
    def chroma_path(self) -> Path:
        return self._resolve(self.chroma_dir)

    @property
    def max_document_bytes(self) -> int:
        return self.max_document_mb * 1024 * 1024

    @property
    def resolved_database_url(self) -> str:
        """Make relative SQLite paths relative to the backend folder, not the cwd."""
        prefix = "sqlite:///"
        url = self.database_url
        if url.startswith(prefix) and not url.startswith("sqlite:////") and ":memory:" not in url:
            rel = url[len(prefix):]
            if not Path(rel).is_absolute():
                return f"{prefix}{(BACKEND_DIR / rel).resolve().as_posix()}"
        return url

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @property
    def gemini_budget_seconds(self) -> float:
        """Hard cap for one request incl. a retry. The backend always answers (success or a clear error) within this."""
        return self.gemini_timeout_seconds + 15

    @property
    def gemini_client_wait_seconds(self) -> float:
        """How long the browser should wait: backend budget + margin, so the server's error always arrives first."""
        return self.gemini_budget_seconds + 20

    @property
    def gemini_key(self) -> str:
        return self.gemini_api_key.strip()


@lru_cache
def get_settings() -> Settings:
    return Settings()
