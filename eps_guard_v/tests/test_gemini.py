"""Gemini writer (Google AI Studio), tested against a simulated API: no key or network needed."""

import json

import httpx
import pytest

from eps_guard import advisor
from eps_guard.config import load_config

cfg = load_config()

GOOD = {
    "headline": "Panel +Z over-temperature", "assessment": "The face stayed in the Sun.", "evidence_sufficient": True,
    "root_causes": [{"cause": "Slow spin", "likelihood": "High", "reasoning": "Lit 100 %", "citations": ["S1"]}],
    "immediate_actions": [{"action": "Watch the temperature", "rationale": "Reversible", "risk": "low",
                           "citations": ["S1"]}],
    "investigation_steps": [{"step": "Check spin rate", "expected_outcome": "Slower than usual", "citations": []}],
    "monitoring": [{"what": "pz_temp_c", "trigger": "above 55 °C"}],
    "operational_impact": "Lower cell efficiency.", "caveats": [],
}
INC = {"incident_id": "INC_T", "orbit_id": "TSURU_2021-03-31", "satellite": "TSURU", "capture_status": "normal",
       "start_t_min": 30.0, "end_t_min": 40.0, "fault_title": "Solar panel over-temperature",
       "fault_type": "panel_over_temperature", "channel": "pz_temp_c", "subsystem": "solar array",
       "severity": "warning", "confidence": 0.8, "confidence_label": "high", "likely_cause": "face kept in the Sun",
       "fault_types": ["panel_over_temperature"], "channels": ["pz_temp_c"], "recurrence": {}, "evidence": [],
       "rag_query": "panel over temperature", "summary": "Solar panel over-temperature on +Z temp."}
SOURCES = [{"sid": "S1", "title": "Handbook", "source": "handbook", "text": "Overheating…"}]


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def _ok(payload: dict, finish="STOP"):
    return httpx.Response(200, json={
        "candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}, "finishReason": finish}],
        "usageMetadata": {"promptTokenCount": 1200, "candidatesTokenCount": 300}, "modelVersion": "gemini-test"})


@pytest.fixture(autouse=True)
def no_pauses(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)      # retries pause for real in the app, not in tests


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")


def test_request_and_parsed_answer():
    seen = {}

    def handler(req):
        seen["url"], seen["key"], seen["body"] = str(req.url), req.headers["x-goog-api-key"], json.loads(req.content)
        return _ok(GOOD)

    sol, meta = advisor.generate_gemini(INC, SOURCES, {}, cfg, http=_client(handler))
    assert seen["url"].endswith(":generateContent") and "gemini" in seen["url"]
    assert seen["key"] == "test-key"
    body = seen["body"]
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert "responseJsonSchema" in body["generationConfig"]
    assert "S1" in body["contents"][0]["parts"][0]["text"] and body["systemInstruction"]["parts"][0]["text"]
    assert sol["root_causes"][0]["likelihood"] == "high"          # normalised
    assert meta["input_tokens"] == 1200 and meta["format"] == "response schema"


def test_retries_without_schema_field_when_rejected():
    calls = []

    def handler(req):
        body = json.loads(req.content)
        calls.append("responseJsonSchema" in body["generationConfig"])
        if calls[-1]:
            return httpx.Response(400, json={"error": {"message": "Unknown field responseJsonSchema (schema)"}})
        assert "JSON Schema" in body["contents"][0]["parts"][0]["text"]
        return _ok(GOOD)

    sol, meta = advisor.generate_gemini(INC, SOURCES, {}, cfg, http=_client(handler))
    assert calls == [True, False] and meta["format"] == "schema in prompt"


@pytest.mark.parametrize("response, title, fix", [
    (httpx.Response(400, json={"error": {"message": "API key not valid. Please pass a valid API key."}}),
     "Google rejected the API key", "Create a new key"),
    (httpx.Response(403, json={"error": {"message": "Permission denied: API not enabled"}}),
     "no access to the Gemini API", "Enable the Gemini API"),
    (httpx.Response(404, json={"error": {"message": "models/x is not found"}}), "was not found", "gemini_model"),
    (httpx.Response(429, json={"error": {"message": "quota exceeded"}}), "quota or rate limit", "Wait a minute"),
    (httpx.Response(400, json={"error": {"message": "User location is not supported"}}), "your location",
     "advisor.writer"),
    (httpx.Response(503, json={"error": {"message": "overloaded"}}), "temporarily unavailable", "few minutes"),
    (_ok(GOOD, finish="MAX_TOKENS"), "cut off", "Generate again"),
    (_ok({"headline": "only this"}), "missing parts", "Generate again"),
    (httpx.Response(200, json={"candidates": [], "promptFeedback": {"blockReason": "SAFETY"}}), "declined",
     "Generate again"),
])
def test_errors_are_clear(response, title, fix):
    with pytest.raises(advisor.WriterError) as ei:
        advisor.generate_gemini(INC, SOURCES, {}, cfg, http=_client(lambda req: response))
    assert title in ei.value.title and fix in ei.value.fix


@pytest.mark.parametrize("exc, title", [(httpx.ConnectError("down"), "Can't reach Google"),
                                        (httpx.ReadTimeout("slow"), "too long")])
def test_network_errors_are_clear(exc, title):
    def handler(req):
        raise exc

    with pytest.raises(advisor.WriterError, match=title):
        advisor.generate_gemini(INC, SOURCES, {}, cfg, http=_client(handler))


def test_key_is_never_shown_in_messages(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSecretKey123456")
    echo = httpx.Response(400, json={"error": {"message": "API key not valid: AIzaSecretKey123456"}})
    with pytest.raises(advisor.WriterError) as ei:
        advisor.generate_gemini(INC, SOURCES, {}, cfg, http=_client(lambda req: echo))
    assert "AIzaSecretKey123456" not in str(ei.value) and "[key hidden]" in ei.value.details


def test_missing_key_message_says_how_to_set_it(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    with pytest.raises(advisor.WriterError) as ei:
        advisor.generate_gemini(INC, SOURCES, {}, cfg)
    assert "export GEMINI_API_KEY" in ei.value.fix


def test_auto_picks_gemini_without_claude_and_falls_back_offline(monkeypatch):
    monkeypatch.setattr(advisor, "llm_status", lambda: (False, "no Claude"))
    assert advisor.auto_writer(cfg)[0] == "gemini"

    def boom(*a, **k):
        raise RuntimeError("network down")

    monkeypatch.setattr(advisor, "generate_gemini", boom)
    retr = advisor.build_index(cfg)
    out = advisor.advise(INC, cfg, mode="auto", retriever=retr, write=False)
    assert out["mode"] == "offline" and "network down" in out["meta"]["reason"]
    with pytest.raises(RuntimeError):
        advisor.advise(INC, cfg, mode="gemini", retriever=retr, write=False)


def test_no_key_means_offline(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    monkeypatch.setattr(advisor, "llm_status", lambda: (False, "no Claude"))
    assert advisor.auto_writer(cfg)[0] == "offline"


@pytest.mark.parametrize("raw", ["“test-key”", '"test-key"', "  test-key\n", "'test-key'"])
def test_quotes_and_spaces_around_the_key_are_removed(monkeypatch, raw):
    monkeypatch.setenv("GEMINI_API_KEY", raw)
    assert advisor.gemini_key() == "test-key"
    assert advisor.gemini_status()[0]


def test_invalid_key_is_reported_and_auto_falls_back(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "abc“def")          # curly quote inside the key
    ok, why = advisor.gemini_status()
    assert not ok and "curly quotes" in why
    monkeypatch.setattr(advisor, "llm_status", lambda: (False, "no Claude"))
    assert advisor.auto_writer(cfg)[0] == "offline"
    with pytest.raises(advisor.WriterError, match="looks wrong"):
        advisor.generate_gemini(INC, SOURCES, {}, cfg, http=_client(lambda req: _ok(GOOD)))


def test_any_writer_crash_falls_back_offline_in_auto_mode(monkeypatch):
    monkeypatch.setattr(advisor, "llm_status", lambda: (False, "no Claude"))

    def crash(*a, **k):
        raise UnicodeEncodeError("ascii", "“", 0, 1, "ordinal not in range")

    monkeypatch.setattr(advisor, "generate_gemini", crash)
    out = advisor.advise(INC, cfg, mode="auto", retriever=advisor.build_index(cfg), write=False)
    assert out["mode"] == "offline" and "failed" in out["meta"]["reason"]
    m = out["meta"]
    assert m["fallback_from"] == "gemini" and m["error_title"].startswith("Unexpected problem") and m["error_fix"]


def test_explicit_mode_raises_a_friendly_error(monkeypatch):
    def fail(*a, **k):
        raise advisor.WriterError("Gemini quota or rate limit reached", "Wait a minute.", "", "gemini")

    monkeypatch.setattr(advisor, "generate_gemini", fail)
    with pytest.raises(advisor.WriterError, match="Wait a minute"):
        advisor.advise(INC, cfg, mode="gemini", retriever=advisor.build_index(cfg), write=False)


def test_temporary_errors_are_retried():
    replies = iter([httpx.Response(503, json={"error": {"message": "busy"}}),
                    httpx.Response(429, json={"error": {"message": "slow down"}}), _ok(GOOD)])
    sol, meta = advisor.generate_gemini(INC, SOURCES, {}, cfg, http=_client(lambda req: next(replies)))
    assert meta["attempts"] == 3 and sol["headline"]


def test_timeouts_are_retried_then_reported():
    calls = []

    def handler(req):
        calls.append(1)
        raise httpx.ReadTimeout("slow")

    with pytest.raises(advisor.WriterError, match="too long"):
        advisor.generate_gemini(INC, SOURCES, {}, cfg, http=_client(handler))
    assert len(calls) == 3                                    # 1 try + 2 retries


def test_permanent_errors_are_not_retried():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(404, json={"error": {"message": "model not found"}})

    with pytest.raises(advisor.WriterError, match="not found"):
        advisor.generate_gemini(INC, SOURCES, {}, cfg, http=_client(handler))
    assert len(calls) == 1
