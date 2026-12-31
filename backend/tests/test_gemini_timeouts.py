"""Offline tests for the time-bounded behaviour: no hidden SDK retries, timeouts are not retried,
unreachable networks fail fast, and the diagnostic reports each step.
Where `_call_once` is replaced, the test checks CONTROL FLOW only (how many calls, which errors) -
not that Gemini works."""
import httpx
import pytest

from app.core.config import Settings
from app.services.gemini_service import GeminiError, GeminiService, classify_error


def svc(**kw) -> GeminiService:
    base = dict(gemini_api_key="test-key-not-real", gemini_model="gemini-3.8-flash", gemini_max_retries=2,
                gemini_timeout_seconds=40, gemini_preflight=False)
    base.update(kw)
    return GeminiService(Settings(_env_file=None, **base))


def test_sdk_client_has_hidden_retries_turned_off():
    s = svc()
    client = s._get_client()
    assert client._api_client._http_options.retry_options.attempts == 1
    assert client._api_client._http_options.timeout == 40_000


def test_a_timeout_is_not_retried(monkeypatch):
    s, calls = svc(), []
    def boom(*a, **k):
        calls.append(k.get("timeout"))
        raise GeminiError(504, "gemini_timeout", "slow")
    monkeypatch.setattr(s, "_call_once", boom)
    with pytest.raises(GeminiError) as e:
        s.generate_text("hi")
    assert e.value.code == "gemini_timeout" and len(calls) == 1 and calls[0] <= 40


def test_transient_errors_retry_within_the_budget(monkeypatch):
    s, calls = svc(), []
    def flaky(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise GeminiError(429, "gemini_rate_limited", "limit")
        return "ok", {}
    monkeypatch.setattr(s, "_call_once", flaky)
    monkeypatch.setattr("app.services.gemini_service.time.sleep", lambda *_: None)
    assert s.generate_text("hi").text == "ok" and len(calls) == 2


def test_unreachable_network_fails_fast_without_calling_the_sdk(monkeypatch):
    s = svc(gemini_preflight=True)
    monkeypatch.setattr("app.services.gemini_service.httpx.get", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectTimeout("dropped")))
    monkeypatch.setattr(s, "_call_once", lambda *a, **k: pytest.fail("SDK must not be called"))
    with pytest.raises(GeminiError) as e:
        s.generate_text("hi")
    assert e.value.code == "gemini_network_error" and e.value.status_code == 503


def test_preflight_success_is_cached_and_can_be_disabled(monkeypatch):
    hits = []
    monkeypatch.setattr("app.services.gemini_service.httpx.get", lambda *a, **k: hits.append(1) or httpx.Response(404))
    s = svc(gemini_preflight=True)
    s._preflight(); s._preflight()
    assert len(hits) == 1                                   # any HTTP response = reachable; cached for a minute
    svc(gemini_preflight=False)._preflight()
    assert len(hits) == 1


def test_connect_timeout_is_a_network_problem_but_read_timeout_is_a_slow_model():
    assert classify_error(httpx.ConnectTimeout("x")).code == "gemini_network_error"
    assert classify_error(httpx.ReadTimeout("x")).code == "gemini_timeout"


def test_diagnose_reports_each_step(monkeypatch):
    nokey = GeminiService(Settings(_env_file=None, gemini_api_key="")).diagnose()
    assert nokey["ok"] is False and [s["name"] for s in nokey["stages"]] == ["Configuration"]
    assert "not set" in nokey["stages"][0]["detail"]

    s = svc()
    monkeypatch.setattr("app.services.gemini_service.httpx.get", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("blocked")))
    r = s.diagnose()
    assert r["ok"] is False and [(x["name"], x["ok"]) for x in r["stages"]] == [("Configuration", True), ("Reach Google", False)]


def test_health_and_status_tell_the_browser_how_long_to_wait(client):
    wait = client.get("/api/health").json()["ai_wait_seconds"]
    assert wait == client.get("/api/gemini/status").json()["wait_seconds"]
    assert wait > Settings(_env_file=None).gemini_timeout_seconds + 15   # browser outlasts the server's own limit


def test_stalled_preflight_is_cut_off_by_wall_clock_deadline(monkeypatch):
    """Regression: httpx timeouts are per network step, so a stalled connection once hung for
    ~15 minutes. The preflight must give up after its wall-clock deadline."""
    import threading
    import time

    release = threading.Event()
    s = svc(gemini_preflight=True, gemini_max_retries=0)  # one attempt: retries have their own tests
    monkeypatch.setattr(s, "PREFLIGHT_DEADLINE_SECONDS", 0.3)
    monkeypatch.setattr("app.services.gemini_service.httpx.get", lambda *a, **k: release.wait(5))
    monkeypatch.setattr(s, "_call_once", lambda *a, **k: pytest.fail("SDK must not be called"))
    t0 = time.monotonic()
    with pytest.raises(GeminiError) as e:
        s.generate_text("hi")
    release.set()
    assert e.value.code == "gemini_network_error"
    assert time.monotonic() - t0 < 3
