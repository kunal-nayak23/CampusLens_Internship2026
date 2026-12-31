"""Reusable Gemini service (official Google Gen AI SDK: `google-genai`).

One place for everything Gemini-related, so every module (Visual Q&A, Digest,
Dot-Connector) calls the model the same way:

    gemini = get_gemini_service()
    gemini.generate_text("...")                               # text only
    gemini.generate_with_images("...", [img])                 # one image + text
    gemini.generate_with_images("...", [img1, img2, img3])    # several images + text
    gemini.generate_json("...", MyPydanticModel, images=[..]) # structured JSON

Two API modes (GEMINI_API_MODE):
  interactions      Google's current recommended API (default since June 2026)
  generate_content  the older API, which Google still fully supports

Privacy rules implemented here:
  * the API key is read only from backend settings and is never logged or returned
  * images / prompts are never logged (only counts, sizes, timings and token usage)
  * Interactions requests use store=False so Google does not keep the interaction
  * error text from upstream is redacted and truncated before reaching the client
"""
from __future__ import annotations

import json
import logging
import re
import time
import threading
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.services.image_service import MODEL_MAX_TOTAL_BYTES, PreparedImage

logger = logging.getLogger("campuslens.gemini")

VALID_MODES = ("interactions", "generate_content")
VALID_THINKING = ("low", "medium", "high")
_KEY_PATTERN = re.compile(r"(?:AIza[0-9A-Za-z_\-]{20,}|AQ\.[0-9A-Za-z_\-]{20,})")


class GeminiError(AppError):
    """A Gemini failure with a user-readable message (JSON error shape via AppError)."""


@dataclass
class GeminiResult:
    text: str
    model: str
    api_mode: str
    latency_ms: int
    usage: dict[str, int | None] = field(default_factory=dict)
    data: Any = None  # parsed JSON for structured requests


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------
def _redact(message: str, key: str = "") -> str:
    message = _KEY_PATTERN.sub("[redacted-key]", message or "")
    if key:
        message = message.replace(key, "[redacted-key]")
    message = " ".join(message.split())
    return message[:300]


def _status_of(exc: BaseException) -> int | None:
    for attr in ("status_code", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    return None


def _chain(exc: BaseException):
    """The exception plus anything it wraps (SDKs often wrap httpx/httpcore errors)."""
    seen, cur = [], exc
    while cur is not None and cur not in seen and len(seen) < 6:
        seen.append(cur)
        cur = cur.__cause__ or cur.__context__
    return seen


def classify_error(exc: BaseException, key: str = "", model: str = "") -> GeminiError:
    """Turn any SDK / network exception into a clear, safe GeminiError."""
    chain = _chain(exc)
    names = " ".join(type(e).__name__ for e in chain)
    status = next((s for s in (_status_of(e) for e in chain) if s is not None), None)
    detail = _redact(getattr(exc, "message", None) or str(exc), key)

    if any(isinstance(e, httpx.ConnectTimeout) for e in chain) or "ConnectTimeout" in names:
        return GeminiError(503, "gemini_network_error",
                           "Could not connect to the Gemini API (the connection timed out). Check your internet "
                           "connection, VPN, proxy or firewall; some college or office networks block Google APIs.")
    if any(isinstance(e, (httpx.TimeoutException, TimeoutError)) for e in chain) or "Timeout" in names:
        return GeminiError(504, "gemini_timeout",
                           "Gemini did not answer in time. Try again, use fewer or smaller images, a shorter "
                           "question, or increase GEMINI_TIMEOUT_SECONDS. Use 'Test connection' on the Gemini Test "
                           "page to check whether Google can be reached at all.")
    if status in (401, 403) or "Authentication" in names or "PermissionDenied" in names:
        return GeminiError(502, "gemini_auth_error",
                           "Gemini rejected the API key or the key has no access to this model. "
                           "Check GEMINI_API_KEY in backend/.env and that the Gemini API is enabled "
                           f"for it. Upstream said: {detail}")
    if status == 404 or "NotFound" in names:
        return GeminiError(502, "gemini_model_not_found",
                           f"Model '{model}' was not found. Set GEMINI_MODEL to a currently available "
                           "model from the official Gemini API models page.")
    if status == 429 or "RateLimit" in names:
        return GeminiError(429, "gemini_rate_limited",
                           "Gemini rate limit or quota reached. Wait a minute and retry, or check your "
                           "plan/quota in Google AI Studio.")
    if status in (400, 422) or "BadRequest" in names or "UnprocessableEntity" in names:
        return GeminiError(502, "gemini_bad_request",
                           f"Gemini could not process this request: {detail}")
    if status is not None and status >= 500:
        return GeminiError(503, "gemini_unavailable",
                           "Gemini is temporarily unavailable. Please retry shortly.")
    if (any(isinstance(e, (httpx.TransportError, ConnectionError, OSError)) for e in chain)
            or any(w in names for w in ("Connect", "Network", "Transport", "DNS", "Resolution"))):
        return GeminiError(503, "gemini_network_error",
                           "Could not reach the Gemini API from the server. Check the internet "
                           "connection, firewall or proxy settings.")
    logger.error("Unclassified Gemini failure: %s", names)
    return GeminiError(502, "gemini_error", f"Unexpected Gemini error ({type(exc).__name__}): {detail}")


def _is_transient(err: GeminiError) -> bool:
    # A timeout is NOT retried: repeating a call that already waited a full timeout only doubles the wait.
    return err.code in {"gemini_rate_limited", "gemini_unavailable", "gemini_network_error"}


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------
class GeminiService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._client = None
        self._local = threading.local()

    # -- configuration ------------------------------------------------------
    @property
    def model(self) -> str:
        return getattr(self._local, "model_override", None) or self.settings.gemini_model.strip()

    @property
    def fallback_models(self) -> list[str]:
        raw = getattr(self.settings, "gemini_fallback_models", "") or ""
        primary = self.settings.gemini_model.strip()
        out = []
        for m in raw.split(","):
            m = m.strip()
            if m and m != primary and m not in out:
                out.append(m)
        return out

    @property
    def api_mode(self) -> str:
        return self.settings.gemini_api_mode.strip().lower()

    def configured(self) -> bool:
        return self.settings.gemini_configured

    def _require_ready(self) -> None:
        if not self.settings.gemini_configured:
            raise GeminiError(503, "gemini_not_configured",
                              "The Gemini API key is not set. Add GEMINI_API_KEY to backend/.env "
                              "and restart the backend.")
        if not self.model:
            raise GeminiError(503, "gemini_model_missing", "GEMINI_MODEL is empty. Set it in backend/.env.")
        if self.api_mode not in VALID_MODES:
            raise GeminiError(503, "gemini_bad_config",
                              f"GEMINI_API_MODE must be one of {', '.join(VALID_MODES)}.")
        level = self.settings.gemini_thinking_level.strip().lower()
        if level and level not in VALID_THINKING:
            raise GeminiError(503, "gemini_bad_config",
                              f"GEMINI_THINKING_LEVEL must be one of {', '.join(VALID_THINKING)} (or empty).")

    def _get_client(self):
        if self._client is None:
            from google import genai  # imported lazily so the app starts without the SDK key
            from google.genai import types

            self._client = genai.Client(
                api_key=self.settings.gemini_key,
                http_options=types.HttpOptions(
                    timeout=int(self.settings.gemini_timeout_seconds * 1000),
                    # The SDK retries silently by default (up to ~4 extra tries). We do our own bounded retry.
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            )
        return self._client

    # -- public API ---------------------------------------------------------
    def generate_text(self, prompt: str, *, system_instruction: str | None = None,
                      timeout: float | None = None) -> GeminiResult:
        return self._generate(prompt, [], system_instruction, None, timeout=timeout)

    def generate_with_images(
        self, prompt: str, images: list[PreparedImage], *, system_instruction: str | None = None
    ) -> GeminiResult:
        if not images:
            raise GeminiError(422, "no_images", "At least one image is required for an image request.")
        return self._generate(prompt, images, system_instruction, None)

    def generate_json(
        self,
        prompt: str,
        schema: type[BaseModel] | dict,
        *,
        images: list[PreparedImage] | None = None,
        system_instruction: str | None = None,
    ) -> GeminiResult:
        """Structured output: the model is constrained to a JSON schema.
        Pass a Pydantic model class to also get a validated instance in `result.data`."""
        json_schema = schema.model_json_schema() if isinstance(schema, type) else schema
        result = self._generate(prompt, images or [], system_instruction, json_schema)
        try:
            parsed = json.loads(_strip_fences(result.text))
        except json.JSONDecodeError:
            raise GeminiError(502, "gemini_invalid_json",
                              "Gemini returned text that is not valid JSON. Please try again.")
        if isinstance(schema, type):
            try:
                parsed = schema.model_validate(parsed)
            except ValidationError as e:
                raise GeminiError(502, "gemini_schema_mismatch",
                                  f"Gemini's JSON did not match the expected structure ({len(e.errors())} problems).")
        result.data = parsed
        return result

    def generate_image(self, prompt: str, images: list[PreparedImage] | None = None) -> tuple[bytes, str, str]:
        """Optional image generation (GEMINI_IMAGE_MODEL). Returns (bytes, mime_type, model). Always uses generate_content."""
        self._require_ready()
        from google.genai import types

        model = (getattr(self.settings, "gemini_image_model", "") or "").strip()
        if not model:
            raise GeminiError(503, "gemini_image_model_missing", "GEMINI_IMAGE_MODEL is empty. Set it in backend/.env.")
        parts: list[Any] = [prompt] + [types.Part.from_bytes(data=i.data, mime_type=i.mime_type) for i in (images or [])]
        last: GeminiError | None = None
        for attempt in range(1 + max(0, self.settings.gemini_max_retries)):
            try:
                self._preflight()
                resp = self._get_client().models.generate_content(
                    model=model, contents=parts,
                    config=types.GenerateContentConfig(response_modalities=["TEXT", "IMAGE"],
                                                       http_options=types.HttpOptions(timeout=int(self.settings.gemini_timeout_seconds * 1000))))
                for cand in getattr(resp, "candidates", None) or []:
                    for part in getattr(getattr(cand, "content", None), "parts", None) or []:
                        blob = getattr(part, "inline_data", None)
                        if blob is not None and getattr(blob, "data", None):
                            logger.info("gemini image ok model=%s bytes=%d", model, len(blob.data))
                            return blob.data, blob.mime_type or "image/png", model
                raise GeminiError(502, "gemini_no_image", "The image model returned no picture (it may have declined the request). Try again.")
            except GeminiError as e:
                last = e
            except Exception as e:
                last = classify_error(e, self.settings.gemini_key, model)
            if not _is_transient(last):
                break
            time.sleep(1.5 * (attempt + 1))
        raise last  # type: ignore[misc]

    def embed_texts(self, texts: list[str], *, task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
        """Embeddings with GEMINI_EMBEDDING_MODEL (used when EMBEDDING_PROVIDER=gemini)."""
        self._require_ready()
        from google.genai import types

        model = self.settings.gemini_embedding_model.strip()
        out: list[list[float]] = []
        for i in range(0, len(texts), 90):
            batch = texts[i:i + 90]
            last: GeminiError | None = None
            for attempt in range(1 + max(0, self.settings.gemini_max_retries)):
                try:
                    self._preflight()
                    resp = self._get_client().models.embed_content(
                        model=model, contents=batch, config=types.EmbedContentConfig(task_type=task_type))
                    out.extend([list(e.values) for e in resp.embeddings])
                    last = None
                    break
                except GeminiError as e:
                    last = e
                except Exception as e:
                    last = classify_error(e, self.settings.gemini_key, model)
                if not _is_transient(last):
                    break
                time.sleep(1.5 * (attempt + 1))
            if last:
                raise last
        return out

    # -- reachability -------------------------------------------------------
    PREFLIGHT_URL = "https://generativelanguage.googleapis.com/"
    PREFLIGHT_DEADLINE_SECONDS = 10.0

    def _preflight(self) -> None:
        """Cheap check that Google can be reached (honours proxy settings). Turns the classic
        "firewall silently drops the connection" hang into a clear error within ~8 seconds."""
        if not self.settings.gemini_preflight:
            return
        if time.monotonic() < getattr(self, "_reachable_until", 0.0):
            return
        # httpx timeouts apply per network step (connect, each read...), not to the whole request,
        # so a stalled connection could exceed 8 s by minutes. Enforce a wall-clock limit with a
        # daemon thread: if it overruns we stop waiting (the thread ends on its own later).
        outcome: dict[str, BaseException | None] = {}

        def probe() -> None:
            try:
                httpx.get(self.PREFLIGHT_URL, timeout=httpx.Timeout(8.0), follow_redirects=False)
                outcome["error"] = None
            except BaseException as exc:  # noqa: BLE001 - reported below
                outcome["error"] = exc

        worker = threading.Thread(target=probe, name="gemini-preflight", daemon=True)
        worker.start()
        worker.join(self.PREFLIGHT_DEADLINE_SECONDS)
        err = outcome.get("error", TimeoutError("preflight exceeded wall-clock deadline"))
        if err is not None and not isinstance(err, (httpx.HTTPError, TimeoutError)):
            raise err
        if err is not None:  # any HTTP *response* means reachable; only transport failures / overruns land here
            logger.warning("gemini preflight failed: %s", type(err).__name__)
            raise GeminiError(503, "gemini_network_error",
                              "This computer cannot reach the Gemini API (generativelanguage.googleapis.com): no answer within "
                              "8 seconds, or the connection was blocked. Check your internet connection, VPN, proxy or firewall; some college or "
                              "office Wi-Fi networks block Google APIs. Try a mobile hotspot to confirm.") from err
        self._reachable_until = time.monotonic() + 60

    def diagnose(self) -> dict:
        """Step-by-step connectivity check used by the 'Test connection' button. Real calls, no simulation."""
        stages: list[dict] = []

        def stage(name: str, fn):
            t0 = time.monotonic()
            try:
                detail = fn() or "OK"
                stages.append({"name": name, "ok": True, "ms": int((time.monotonic() - t0) * 1000), "detail": detail})
                return True
            except GeminiError as e:
                stages.append({"name": name, "ok": False, "ms": int((time.monotonic() - t0) * 1000),
                               "detail": f"{e.message} ({e.code})"})
            except Exception as e:  # unexpected: still report it, safely
                err = classify_error(e, self.settings.gemini_key, self.model)
                stages.append({"name": name, "ok": False, "ms": int((time.monotonic() - t0) * 1000),
                               "detail": f"{err.message} ({err.code})"})
            return False

        def config():
            self._require_ready()
            return f"model {self.model}, {self.api_mode} API"

        def reach():
            self._reachable_until = 0.0
            self._preflight_force()
            return "Google's servers answered"

        def ask():
            r = self._generate("Reply with the single word: OK", [], None, None, timeout=30.0, retries=0)
            return f"Gemini replied \"{r.text[:40]}\" in {r.latency_ms / 1000:.1f}s"

        ok = stage("Configuration", config) and stage("Reach Google", reach) and stage("Ask Gemini (text)", ask)
        return {"ok": bool(ok), "stages": stages}

    def _preflight_force(self) -> None:
        enabled, self.settings.gemini_preflight = self.settings.gemini_preflight, True
        try:
            self._preflight()
        finally:
            self.settings.gemini_preflight = enabled

    # -- request building (pure functions, unit-tested without network) -----
    def build_interactions_body(self, prompt, images, system_instruction, json_schema) -> dict:
        s = self.settings
        content: list[dict] = [{"type": "text", "text": prompt}]
        import base64

        for img in images:
            content.append({"type": "image", "mime_type": img.mime_type,
                            "data": base64.b64encode(img.data).decode("ascii")})
        gen_cfg: dict[str, Any] = {"max_output_tokens": s.gemini_max_output_tokens}
        level = s.gemini_thinking_level.strip().lower()
        if level:
            gen_cfg["thinking_level"] = level
        body: dict[str, Any] = {
            "model": self.model,
            "input": content,
            "generation_config": gen_cfg,
            "store": False,  # do not keep campus photos in Google's interaction store
        }
        if system_instruction:
            body["system_instruction"] = system_instruction
        if json_schema is not None:
            body["response_format"] = {"type": "text", "mime_type": "application/json", "schema": json_schema}
        return body

    def build_generate_content_args(self, prompt, images, system_instruction, json_schema, timeout=None) -> dict:
        from google.genai import types

        s = self.settings
        parts: list[Any] = [prompt] + [types.Part.from_bytes(data=i.data, mime_type=i.mime_type) for i in images]
        cfg: dict[str, Any] = {"max_output_tokens": s.gemini_max_output_tokens}
        if timeout:
            cfg["http_options"] = types.HttpOptions(timeout=int(timeout * 1000))
        level = s.gemini_thinking_level.strip().lower()
        if level:
            cfg["thinking_config"] = types.ThinkingConfig(thinking_level=level)
        if system_instruction:
            cfg["system_instruction"] = system_instruction
        if json_schema is not None:
            cfg["response_mime_type"] = "application/json"
            cfg["response_json_schema"] = json_schema
        return {"model": self.model, "contents": parts, "config": types.GenerateContentConfig(**cfg)}

    # -- execution ----------------------------------------------------------
    def _generate(self, prompt, images, system_instruction, json_schema, *,
                  timeout: float | None = None, retries: int | None = None) -> GeminiResult:
        self._require_ready()
        if not prompt or not prompt.strip():
            raise GeminiError(422, "empty_prompt", "The prompt is empty.")
        total = sum(len(i.data) for i in images)
        if total > MODEL_MAX_TOTAL_BYTES:
            raise GeminiError(413, "request_too_large",
                              "The images together are too large to send. Use fewer or smaller images.")

        per_attempt = timeout or self.settings.gemini_timeout_seconds
        budget = per_attempt + 15 if timeout is None else per_attempt  # hard cap for the whole request
        attempts = 1 + max(0, self.settings.gemini_max_retries if retries is None else retries)
        fallbacks = self.fallback_models if retries is None else []
        candidates = [self.settings.gemini_model.strip()] + fallbacks
        started = time.monotonic()
        last: GeminiError | None = None
        for attempt in range(1, attempts + 1):
            active_model = candidates[min(attempt - 1, len(candidates) - 1)]
            self._local.model_override = active_model
            remaining = budget - (time.monotonic() - started)
            try:
                self._preflight()
                remaining = budget - (time.monotonic() - started)
                text, usage = self._call_once(prompt, images, system_instruction, json_schema,
                                              timeout=max(5.0, min(per_attempt, remaining)))
                latency = int((time.monotonic() - started) * 1000)
                logger.info("gemini ok mode=%s model=%s images=%d bytes=%d prompt_chars=%d "
                            "structured=%s latency_ms=%d usage=%s attempt=%d",
                            self.api_mode, active_model, len(images), total, len(prompt),
                            json_schema is not None, latency, usage, attempt)
                return GeminiResult(text=text, model=active_model, api_mode=self.api_mode,
                                    latency_ms=latency, usage=usage)
            except GeminiError as e:
                last = e
            except Exception as e:  # SDK / network errors
                last = classify_error(e, self.settings.gemini_key, active_model)
            finally:
                self._local.model_override = None
            elapsed = time.monotonic() - started
            logger.warning("gemini failed model=%s code=%s attempt=%d/%d after %.1fs", active_model, last.code, attempt, attempts, elapsed)
            backoff = 1.5 * attempt
            if attempt < attempts and _is_transient(last) and (budget - elapsed - backoff) > 10:
                time.sleep(backoff)
                continue
            break
        raise last  # type: ignore[misc]

    def _call_once(self, prompt, images, system_instruction, json_schema, timeout: float) -> tuple[str, dict]:
        client = self._get_client()
        if self.api_mode == "interactions":
            body = self.build_interactions_body(prompt, images, system_instruction, json_schema)
            interaction = client.interactions.create(timeout=timeout, **body)
            status = getattr(interaction, "status", None)
            text = (getattr(interaction, "output_text", None) or "").strip()
            if status not in (None, "completed", "incomplete") or (status == "incomplete" and not text):
                errs = getattr(interaction, "errors", None)
                raise GeminiError(502, "gemini_failed",
                                  f"Gemini did not complete the request (status: {status})."
                                  + (f" {_redact(str(errs), self.settings.gemini_key)}" if errs else ""))
            if not text:
                raise GeminiError(502, "gemini_empty_response", "Gemini returned an empty answer.")
            if status == "incomplete":
                raise GeminiError(502, "gemini_truncated",
                                  "The answer was cut off at the output limit. Increase "
                                  "GEMINI_MAX_OUTPUT_TOKENS or ask for a shorter answer.")
            u = getattr(interaction, "usage", None)
            usage = {"input_tokens": getattr(u, "total_input_tokens", None),
                     "output_tokens": getattr(u, "total_output_tokens", None),
                     "thought_tokens": getattr(u, "total_thought_tokens", None),
                     "total_tokens": getattr(u, "total_tokens", None)}
            return text, usage

        args = self.build_generate_content_args(prompt, images, system_instruction, json_schema, timeout)
        response = client.models.generate_content(**args)
        feedback = getattr(response, "prompt_feedback", None)
        block = getattr(feedback, "block_reason", None)
        if block:
            raise GeminiError(422, "gemini_blocked",
                              f"Gemini blocked this request ({getattr(block, 'name', block)}). "
                              "Try a different image or question.")
        text = (getattr(response, "text", None) or "").strip()
        if not text:
            cands = getattr(response, "candidates", None) or []
            reason = getattr(getattr(cands[0], "finish_reason", None), "name", None) if cands else None
            raise GeminiError(502, "gemini_empty_response",
                              "Gemini returned no answer" + (f" (finish reason: {reason})." if reason else "."))
        um = getattr(response, "usage_metadata", None)
        usage = {"input_tokens": getattr(um, "prompt_token_count", None),
                 "output_tokens": getattr(um, "candidates_token_count", None),
                 "thought_tokens": getattr(um, "thoughts_token_count", None),
                 "total_tokens": getattr(um, "total_token_count", None)}
        return text, usage


def _strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\s*", "", t)
        t = re.sub(r"\s*```$", "", t)
    return t.strip()


@lru_cache
def get_gemini_service() -> GeminiService:
    return GeminiService(get_settings())
