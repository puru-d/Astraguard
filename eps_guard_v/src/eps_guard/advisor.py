"""Generate a suggested fix for an incident from its evidence and retrieved passages.

Three generators produce the same JSON structure (``SOLUTION_SCHEMA``):

* ``llm``     Claude (Anthropic API) with structured outputs. The system prompt (rules, fleet
              facts, the whole fault catalogue) is stable and cached; the incident evidence,
              orbit context and retrieved passages go in the user turn. Claude may cite only
              the passage ids it is given ([S1], [S2], ...); unknown ids are removed and reported.
* ``gemini``  Google Gemini (Google AI Studio key in GOOGLE_API_KEY or GEMINI_API_KEY), called
              over REST with the same instructions and a JSON response; the answer's structure is
              checked here before use.
* ``offline`` Deterministic, from the fault catalogue and the evidence checks. Used when no
              API credentials are available, when a call fails in ``auto`` mode, and as a baseline.

``auto`` picks Claude if Anthropic credentials are set, otherwise Gemini if a Google key is set,
otherwise offline (``advisor.writer`` in config/eps.yaml can force one).

Every solution is saved to ``data/processed/solutions/<incident>__<mode>.json`` with the
sources it was given, so a recommendation can always be traced back to its evidence.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .config import Config
from .context import orbit_context
from .faults import load_catalogue
from .kb import Passage, Retriever, build_index
from .schema import CHANNELS, channel_label

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
WRITER_LABELS = {"llm": "Claude (Anthropic API)", "gemini": "Gemini (Google AI Studio)",
                 "offline": "Offline (catalogue + evidence, no LLM)"}

_CITED_ITEM = {"type": "array", "items": {"type": "string"}}
SOLUTION_SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "assessment": {"type": "string"},
        "evidence_sufficient": {"type": "boolean"},
        "root_causes": {"type": "array", "items": {
            "type": "object",
            "properties": {"cause": {"type": "string"},
                           "likelihood": {"type": "string", "enum": ["high", "medium", "low"]},
                           "reasoning": {"type": "string"}, "citations": _CITED_ITEM},
            "required": ["cause", "likelihood", "reasoning", "citations"], "additionalProperties": False}},
        "immediate_actions": {"type": "array", "items": {
            "type": "object",
            "properties": {"action": {"type": "string"}, "rationale": {"type": "string"},
                           "risk": {"type": "string", "enum": ["low", "medium", "high"]},
                           "citations": _CITED_ITEM},
            "required": ["action", "rationale", "risk", "citations"], "additionalProperties": False}},
        "investigation_steps": {"type": "array", "items": {
            "type": "object",
            "properties": {"step": {"type": "string"}, "expected_outcome": {"type": "string"},
                           "citations": _CITED_ITEM},
            "required": ["step", "expected_outcome", "citations"], "additionalProperties": False}},
        "monitoring": {"type": "array", "items": {
            "type": "object", "properties": {"what": {"type": "string"}, "trigger": {"type": "string"}},
            "required": ["what", "trigger"], "additionalProperties": False}},
        "operational_impact": {"type": "string"},
        "caveats": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["headline", "assessment", "evidence_sufficient", "root_causes", "immediate_actions",
                 "investigation_steps", "monitoring", "operational_impact", "caveats"],
    "additionalProperties": False,
}

RULES = """You are an electrical power system (EPS) engineer supporting the operations team of a 1U CubeSat
fleet. For one diagnosed incident you receive: automated evidence checks computed from telemetry,
orbit context, fleet history, and numbered source passages ([S1], [S2], ...).

Write a recommendation that an operator can act on:
- Base every claim on the incident evidence or on the source passages. Cite passages by their ids in
  the `citations` fields (for example ["S1", "S3"]). Use only ids you were given; never invent sources.
- Never invent measurements. Quote numbers only as they appear in the evidence.
- Rank root causes by how well the evidence supports them, and say what would distinguish them.
- Order immediate actions from lowest to highest risk. Prefer reversible, observation-only steps first.
  Actions that command the spacecraft must say they need the mission's procedures and team approval.
- If the evidence is weak or contradictory, set evidence_sufficient to false and say what data is missing.
- Consider orbit geometry (eclipse season, solar eclipses) before blaming hardware; lunar eclipses do not
  affect the EPS.
- Be concise: short sentences, no filler."""


def _system_prompt(cfg: Config) -> str:
    """Stable across incidents (so it can be cached): rules + fleet facts + full fault catalogue."""
    facts = (cfg.root / "knowledge" / "authored" / "birds_eps_system.md").read_text()
    catalogue = yaml.safe_dump(load_catalogue(cfg), sort_keys=True, allow_unicode=True, width=100)
    return (f"{RULES}\n\n<fleet_facts>\n{facts}\n</fleet_facts>\n\n"
            f"<fault_catalogue>\n{catalogue}</fault_catalogue>")


def _incident_brief(inc: dict) -> str:
    ev = "\n".join(f"- [{e['verdict']}] {e['check']}: {e['detail']}" for e in inc["evidence"])
    rec = inc.get("recurrence") or {}
    where = channel_label(inc["channel"]) if inc["channel"] in CHANNELS else inc["channel"]
    lines = [
        f"Incident {inc['incident_id']} on {inc['satellite']} (capture {inc['orbit_id']}, "
        f"{inc['start_t_min']:.1f}-{inc['end_t_min']:.1f} min, {inc['capture_status']} capture)",
        f"Diagnosis: {inc['fault_title']} ({inc['fault_type']}) on {where}; subsystem {inc['subsystem']}",
        f"Severity: {inc['severity']}; confidence {inc['confidence']} ({inc['confidence_label']}); "
        f"detector likely cause: {inc.get('likely_cause') or 'unknown'}",
        f"Related fault types: {', '.join(inc['fault_types'])}; channels: {', '.join(inc['channels'])}",
        f"Fleet history: {rec.get('captures_with_same_fault', 'n/a')} of {rec.get('captures_of_satellite', 'n/a')} "
        f"captures of this satellite show the same fault",
        "Evidence checks:", ev or "- none",
    ]
    return "\n".join(lines)


def _sources_block(sources: list[dict]) -> str:
    return "\n\n".join(f"[{s['sid']}] {s['title']}\nSource: {s['source']}\n{s['text']}" for s in sources)


def retrieve_sources(inc: dict, retriever: Retriever, k: int = 6) -> list[dict]:
    hits = retriever.search(inc["rag_query"], inc["fault_type"], k)
    return [{"sid": f"S{n}", "pid": p.pid, "title": p.title, "source": p.source, "kind": p.kind,
             "faults": p.faults, "text": p.text, "score": score} for n, (p, score) in enumerate(hits, start=1)]


def _user_prompt(inc: dict, sources: list[dict], octx: dict) -> str:
    return (f"<incident>\n{_incident_brief(inc)}\n</incident>\n\n"
            f"<orbit_context>\n" + "\n".join(f"- {f}" for f in octx.get("facts", []))
            + "\nLimitations: " + " ".join(octx.get("limitations", [])) + "\n</orbit_context>\n\n"
            f"<sources>\n{_sources_block(sources)}\n</sources>\n\n"
            "Write the recommendation for this incident.")


# ----------------------------------------------------------------------------- errors


class WriterError(RuntimeError):
    """A suggestion writer (Claude or Gemini) failed. Carries a message an operator can act on:
    ``title`` (what happened), ``fix`` (what to do) and ``details`` (the provider's own words)."""

    def __init__(self, title: str, fix: str, details: str = "", writer: str = ""):
        self.title, self.fix, self.details, self.writer = title, fix, _redact(details), writer
        super().__init__(f"{title}. {fix}" + (f" (details: {self.details})" if self.details else ""))


def _redact(text: str) -> str:
    """Never show an API key in a message, even if a provider echoes it."""
    text = str(text or "")[:400]
    for name in ("GOOGLE_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        k = _clean_key(os.environ.get(name))
        if k and len(k) > 6:
            text = text.replace(k, "[key hidden]")
    return text


def explain_error(e: BaseException, writer: str = "") -> WriterError:
    """Any exception as a WriterError, so the app can always show a proper message."""
    if isinstance(e, WriterError):
        return e
    name = WRITER_LABELS.get(writer, "the suggestion writer").split(" (")[0]
    return WriterError(f"Unexpected problem in {name}",
                       "The offline suggestion is used instead. If it keeps happening, send the details to the "
                       "developer.", f"{type(e).__name__}: {e}", writer)


RETRY_STATUS = {429, 500, 502, 503, 504}     # temporary: worth another try
RETRY_PAUSES_S = (2.0, 6.0)                  # pause before the 2nd and 3rd attempt

SET_GEMINI_KEY = 'In the terminal that starts the app run  export GEMINI_API_KEY="your-key"  and restart the app.'


# ----------------------------------------------------------------------------- LLM


def llm_status() -> tuple[bool, str]:
    """Can we call Claude? (SDK installed + some credential the SDK can resolve.)"""
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False, "Anthropic SDK not installed (pip install anthropic)"
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True, "credentials from environment"
    if (Path.home() / ".config" / "anthropic").exists():
        return True, "credentials from an `ant auth login` profile"
    return False, "no Anthropic credentials (set ANTHROPIC_API_KEY or run `ant auth login`)"


def generate_llm(inc: dict, sources: list[dict], octx: dict, cfg: Config, client=None) -> tuple[dict, dict]:
    """Call Claude with structured outputs. Returns (solution, call metadata)."""
    import anthropic

    acfg = cfg.get("advisor", {}) or {}
    client = client or anthropic.Anthropic(timeout=float(acfg.get("timeout_s", 120)),
                                           max_retries=int(acfg.get("retries", 2)))
    user = _user_prompt(inc, sources, octx)
    try:
        resp = client.beta.messages.create(
            model=acfg.get("model", DEFAULT_MODEL),
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",                      # re-run on a fallback model if declined
            output_config={"effort": acfg.get("effort", "high"),
                           "format": {"type": "json_schema", "schema": SOLUTION_SCHEMA}},
            system=[{"type": "text", "text": _system_prompt(cfg), "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user}],
        )
    except anthropic.AuthenticationError as e:
        raise WriterError("Anthropic rejected the API key", "Check ANTHROPIC_API_KEY (or run `ant auth login`) and "
                          "restart the app.", str(e), "llm") from e
    except anthropic.PermissionDeniedError as e:
        raise WriterError("The Anthropic key has no access to this model", "Use another key, or change "
                          "advisor.model in config/eps.yaml.", str(e), "llm") from e
    except anthropic.NotFoundError as e:
        raise WriterError(f"Claude model '{acfg.get('model', DEFAULT_MODEL)}' was not found",
                          "Set advisor.model in config/eps.yaml to an available model.", str(e), "llm") from e
    except anthropic.RateLimitError as e:
        raise WriterError("Anthropic rate limit or quota reached", "Wait a minute and try again, or check your "
                          "plan in the Anthropic Console.", str(e), "llm") from e
    except anthropic.BadRequestError as e:
        raise WriterError("Anthropic rejected the request", "Send the details to the developer; the offline "
                          "suggestion is used meanwhile.", e.message, "llm") from e
    except anthropic.APITimeoutError as e:
        raise WriterError("Claude took too long to answer", "Try again; lower advisor.effort in config/eps.yaml "
                          "for faster answers.", "", "llm") from e
    except anthropic.APIConnectionError as e:
        raise WriterError("Can't reach the Anthropic API", "Check the internet connection (and any proxy or "
                          "firewall).", "", "llm") from e
    except anthropic.APIStatusError as e:
        if e.status_code >= 500:
            raise WriterError("Claude is temporarily unavailable", "Try again in a few minutes.",
                              f"{e.status_code}: {e.message}", "llm") from e
        raise WriterError(f"Anthropic returned an unexpected error ({e.status_code})", "Try again; send the "
                          "details to the developer if it repeats.", e.message, "llm") from e

    if resp.stop_reason == "refusal":
        cat = getattr(resp.stop_details, "category", None) if resp.stop_details else None
        raise WriterError("Claude declined to write this suggestion", "Use Gemini or the offline generator for "
                          "this incident.", f"category: {cat}", "llm")
    if resp.stop_reason == "max_tokens":
        raise WriterError("Claude's answer was cut off", "Generate again.", "", "llm")
    text = next(b.text for b in resp.content if b.type == "text")
    usage = resp.usage
    meta = {"model": resp.model, "request_id": getattr(resp, "_request_id", None),
            "input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
            "cache_read_input_tokens": getattr(usage, "cache_read_input_tokens", None),
            "cache_creation_input_tokens": getattr(usage, "cache_creation_input_tokens", None)}
    return json.loads(text), meta


# ------------------------------------------------------------------------- Gemini


_QUOTES = "\"'\u201c\u201d\u2018\u2019`"


def _clean_key(raw: str | None) -> str | None:
    """Keys pasted from documents or chats often carry quotes (incl. curly “ ”) or spaces around them."""
    if raw is None:
        return None
    return raw.strip().strip(_QUOTES).strip() or None


def gemini_key() -> str | None:
    # Google's docs: GOOGLE_API_KEY takes precedence when both are set.
    return _clean_key(os.environ.get("GOOGLE_API_KEY")) or _clean_key(os.environ.get("GEMINI_API_KEY"))


def _key_problem(key: str) -> str | None:
    if not key.isascii() or any(c.isspace() for c in key):
        name = "GOOGLE_API_KEY" if _clean_key(os.environ.get("GOOGLE_API_KEY")) else "GEMINI_API_KEY"
        return (f"the Google AI Studio key in {name} contains characters a key can't have (for example curly "
                f"quotes or spaces from copy-paste); set it again with straight quotes: "
                f'export {name}="your-key"')
    return None


def gemini_status() -> tuple[bool, str]:
    key = gemini_key()
    if not key:
        return False, "no Google AI Studio key (set GEMINI_API_KEY or GOOGLE_API_KEY)"
    problem = _key_problem(key)
    if problem:
        return False, problem
    return True, "Google AI Studio key from the environment"


def check_solution(sol, schema: dict = SOLUTION_SCHEMA, path: str = "solution") -> dict:
    """Make sure a model's JSON has the expected structure; drop unexpected keys. Raises RuntimeError."""
    t = schema.get("type")
    if t == "object":
        if not isinstance(sol, dict):
            raise RuntimeError(f"{path} should be an object")
        props = schema.get("properties", {})
        missing = [k for k in schema.get("required", []) if k not in sol]
        if missing:
            raise RuntimeError(f"{path} is missing {', '.join(missing)}")
        return {k: check_solution(sol[k], props[k], f"{path}.{k}") for k in props if k in sol}
    if t == "array":
        if not isinstance(sol, list):
            raise RuntimeError(f"{path} should be a list")
        return [check_solution(x, schema["items"], f"{path}[{i}]") for i, x in enumerate(sol)]
    if t == "string":
        if not isinstance(sol, str):
            raise RuntimeError(f"{path} should be text")
        if "enum" in schema and sol.lower() not in schema["enum"]:
            raise RuntimeError(f"{path} should be one of {schema['enum']}")
        return sol.lower() if "enum" in schema else sol
    if t == "boolean":
        if not isinstance(sol, bool):
            raise RuntimeError(f"{path} should be true or false")
    return sol


def generate_gemini(inc: dict, sources: list[dict], octx: dict, cfg: Config, http=None) -> tuple[dict, dict]:
    """Call Gemini (Google AI Studio) over REST with a JSON answer. Returns (solution, call metadata).

    Asks for the JSON schema first; if the API rejects that field, retries once with the schema
    written into the prompt instead. The answer is checked with ``check_solution`` either way.
    """
    import httpx

    key = gemini_key()
    if not key:
        raise WriterError("No Google AI Studio key is set", SET_GEMINI_KEY, "", "gemini")
    problem = _key_problem(key)
    if problem:
        raise WriterError("The Google AI Studio key looks wrong", "It contains characters a key can't have, "
                          "usually curly quotes or spaces from copy-paste. " + SET_GEMINI_KEY, "", "gemini")
    acfg = cfg.get("advisor", {}) or {}
    model = acfg.get("gemini_model", DEFAULT_GEMINI_MODEL)
    system, user = _system_prompt(cfg), _user_prompt(inc, sources, octx)
    timeout = float(acfg.get("gemini_timeout_s", 60))
    retries = int(acfg.get("retries", 2))
    http = http or httpx.Client(timeout=httpx.Timeout(timeout, connect=10.0))

    def body(with_schema: bool) -> dict:
        gen = {"responseMimeType": "application/json", "maxOutputTokens": 16000}
        text = user
        if with_schema:
            gen["responseJsonSchema"] = SOLUTION_SCHEMA
        else:
            text += ("\n\nAnswer with one JSON object that matches this JSON Schema exactly:\n"
                     + json.dumps(SOLUTION_SCHEMA))
        return {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": text}]}], "generationConfig": gen}

    def call(with_schema: bool):
        try:
            return http.post(GEMINI_URL.format(model=model), json=body(with_schema),
                             headers={"x-goog-api-key": key, "Content-Type": "application/json"})
        except httpx.TimeoutException as e:
            raise WriterError("Gemini took too long to answer", "It was tried again automatically. Press Retry later; "
                              "if it keeps happening, choose a faster model (advisor.gemini_model) or raise "
                              "advisor.gemini_timeout_s in config/eps.yaml.", "", "gemini") from e
        except httpx.ConnectError as e:
            raise WriterError("Can't reach Google's servers", "Check the internet connection (and any proxy or "
                              "firewall).", type(e).__name__, "gemini") from e
        except httpx.HTTPError as e:
            raise WriterError("Network problem while calling Gemini", "Try again.", type(e).__name__, "gemini") from e
        except (UnicodeError, ValueError) as e:
            raise WriterError("The Google AI Studio key looks wrong", SET_GEMINI_KEY, type(e).__name__,
                              "gemini") from e

    def err(r) -> str:
        try:
            return r.json().get("error", {}).get("message", r.text[:300])
        except ValueError:
            return r.text[:300]

    import time

    attempts = 0

    def call_with_retry(with_schema: bool):
        """Temporary problems (time-out, network, quota, Google busy) are retried with short pauses."""
        nonlocal attempts
        for i in range(retries + 1):
            attempts += 1
            try:
                r = call(with_schema)
            except WriterError as e:
                if i == retries or e.title.startswith("The Google AI Studio key"):
                    raise
                time.sleep(RETRY_PAUSES_S[min(i, len(RETRY_PAUSES_S) - 1)])
                continue
            if r.status_code in RETRY_STATUS and i < retries:
                time.sleep(RETRY_PAUSES_S[min(i, len(RETRY_PAUSES_S) - 1)])
                continue
            return r

    schema_mode = "response schema"
    r = call_with_retry(True)
    if r.status_code == 400 and "schema" in err(r).lower():
        r, schema_mode = call_with_retry(False), "schema in prompt"
    if r.status_code >= 400:
        raise _gemini_http_error(r.status_code, err(r), model)
    data = r.json()
    cands = data.get("candidates") or []
    if not cands:
        block = (data.get("promptFeedback") or {}).get("blockReason")
        raise WriterError("Gemini declined to answer", "Generate again; if it repeats, use Claude or the offline "
                          "generator for this incident.", f"blocked: {block}" if block else "", "gemini")
    cand = cands[0]
    reason = cand.get("finishReason")
    if reason == "MAX_TOKENS":
        raise WriterError("Gemini's answer was cut off before it was complete", "Generate again.", "", "gemini")
    if reason not in (None, "STOP"):
        raise WriterError("Gemini stopped without a usable answer", "Generate again; if it repeats, use the "
                          "offline generator.", f"finish reason: {reason}", "gemini")
    text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", [])).strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    try:
        sol = check_solution(json.loads(text))
    except json.JSONDecodeError as e:
        raise WriterError("Gemini's answer wasn't in the expected format", "Generate again.",
                          "not valid JSON", "gemini") from e
    except RuntimeError as e:
        raise WriterError("Gemini's answer was missing parts of the suggestion", "Generate again.", str(e),
                          "gemini") from e
    usage = data.get("usageMetadata") or {}
    meta = {"model": data.get("modelVersion", model), "input_tokens": usage.get("promptTokenCount"),
            "output_tokens": usage.get("candidatesTokenCount"), "format": schema_mode, "attempts": attempts}
    return sol, meta


def _gemini_http_error(code: int, msg: str, model: str) -> WriterError:
    low = msg.lower()
    if "api key" in low or "api_key" in low or code in (401,) or (code == 403 and "permission" not in low):
        return WriterError("Google rejected the API key", "Create a new key in Google AI Studio. " + SET_GEMINI_KEY,
                           msg, "gemini")
    if code == 403:
        return WriterError("This key has no access to the Gemini API", "Enable the Gemini API for the key's "
                           "project in Google AI Studio, or create a new key there.", msg, "gemini")
    if code == 404 or "not found" in low:
        return WriterError(f"Gemini model '{model}' was not found", "Pick a model listed in Google AI Studio and "
                           "set advisor.gemini_model in config/eps.yaml.", msg, "gemini")
    if code == 429:
        return WriterError("Gemini quota or rate limit reached", "Wait a minute and try again, or check your quota "
                           "in Google AI Studio.", msg, "gemini")
    if "location" in low or "region" in low:
        return WriterError("Gemini isn't available from your location", "Use Claude or the offline generator "
                           "(advisor.writer in config/eps.yaml).", msg, "gemini")
    if code >= 500:
        return WriterError("Gemini is temporarily unavailable", "Try again in a few minutes.", f"{code}: {msg}",
                           "gemini")
    return WriterError(f"Gemini rejected the request ({code})", "Send the details to the developer; the offline "
                       "suggestion is used meanwhile.", msg, "gemini")


def auto_writer(cfg: Config | None = None) -> tuple[str, str]:
    """Which generator ``auto`` uses, and why: (mode, reason)."""
    want = ((cfg.get("advisor", {}) or {}).get("writer", "auto") if cfg else "auto") or "auto"
    c_ok, c_why = llm_status()
    g_ok, g_why = gemini_status()
    if want in ("claude", "llm") and c_ok:
        return "llm", c_why
    if want == "gemini" and g_ok:
        return "gemini", g_why
    if want == "offline":
        return "offline", "offline chosen in config"
    if c_ok:
        return "llm", c_why
    if g_ok:
        return "gemini", g_why
    return "offline", f"{c_why}; {g_why}"


# ------------------------------------------------------------------------- offline


def _impact(inc: dict) -> str:
    ft = inc["fault_type"]
    if ft in ("panel_open_circuit", "panel_degradation"):
        loss = "contributes nothing" if ft == "panel_open_circuit" else "contributes only part of its output"
        return (f"One of the five solar faces {loss}, so orbit-average generation is reduced; the margin over the "
                f"eclipse load shrinks, most in orbits where that face would have faced the Sun.")
    if ft.startswith("battery_overcurrent") or ft == "battery_undervoltage":
        return "Short, deep battery discharges raise depth of discharge and stress the NiMH cells if repeated in eclipse."
    if ft == "charge_path_fault":
        return "The battery is not being recharged; repeated over orbits this drains it toward safe mode."
    if ft == "stuck_sensor":
        return "No direct power loss, but detectors and the power budget cannot trust this channel."
    if ft == "panel_over_temperature":
        return "Hot cells convert less efficiently; a faulty thermistor would also mislead thermal control."
    if ft in ("extended_eclipse", "no_eclipse_observed"):
        return "Affects the energy balance through generation time; confirm whether geometry explains it."
    return "Unclear until the cause is confirmed; treat as an early warning."


_COMMANDING = ("power-cycle", "power cycle", "safe mode", "enable", "disable", "limit ", "shed",
               "delay charging", "reduce charge", "reduce simultaneous", "command")


def _action(text: str, cite: list[str]) -> dict:
    """Catalogue action -> structured action. Anything that commands the spacecraft is at least
    medium risk and is flagged as needing the mission's procedure and team approval."""
    commanding = any(k in text.lower() for k in _COMMANDING)
    if commanding:
        return {"action": f"{text} (per the mission's procedure, with team approval)",
                "rationale": "Changes spacecraft state; confirm the diagnosis first.",
                "risk": "high" if "safe mode" in text.lower() else "medium", "citations": cite}
    return {"action": text, "rationale": "Planning or monitoring step; does not command the spacecraft.",
            "risk": "low", "citations": cite}


def _same_idea(a: str, b: str) -> bool:
    """Crude duplicate check for cause phrases: share at least half of the smaller word set."""
    from .kb import tokenize

    wa, wb = set(tokenize(a)), set(tokenize(b))
    return bool(wa and wb) and len(wa & wb) / min(len(wa), len(wb)) >= 0.5


def generate_offline(inc: dict, sources: list[dict], octx: dict, cfg: Config) -> dict:
    cat = load_catalogue(cfg).get(inc["fault_type"], {})
    # cite the catalogue entry plus the most specific tagged sections (handbook first)
    tagged = [s for s in sources if inc["fault_type"] in s["faults"]]
    tagged.sort(key=lambda s: (s["kind"] != "catalogue", "handbook" not in s["pid"]))
    cite = [s["sid"] for s in tagged[:3]] or [s["sid"] for s in sources[:1]]
    sup = [e for e in inc["evidence"] if e["verdict"] == "supports"]
    con = [e for e in inc["evidence"] if e["verdict"] == "contradicts"]
    lead = inc.get("likely_cause")
    lead_why = "; ".join(e["detail"] for e in inc["evidence"] if e.get("cause_hint") == lead) or \
        "; ".join(e["detail"] for e in sup[:2]) or "Leading cause from the fault catalogue."
    causes = [{"cause": lead, "likelihood": "high" if inc["confidence"] >= 0.75 else "medium",
               "reasoning": lead_why, "citations": cite}] if lead else []
    for c in cat.get("likely_causes", []):
        if not lead or not _same_idea(c, lead):
            causes.append({"cause": c, "likelihood": "low",
                           "reasoning": "Alternative listed in the fault catalogue; not singled out by the evidence.",
                           "citations": cite[:1]})
    where = channel_label(inc["channel"]) if inc["channel"] in CHANNELS else inc["channel"]
    return {
        "headline": f"{inc['fault_title']} on {where} ({inc['orbit_id']})",
        "assessment": inc["summary"] + (" Supporting: " + " ".join(e["detail"] for e in sup) if sup else "")
        + (" Against: " + " ".join(e["detail"] for e in con) if con else ""),
        "evidence_sufficient": inc["confidence"] >= 0.5 and not con,
        "root_causes": causes[:4],
        "immediate_actions": sorted(
            [_action(a, cite) for a in cat.get("operator_actions", [])],
            key=lambda a: ["low", "medium", "high"].index(a["risk"])),
        "investigation_steps": [{"step": s, "expected_outcome": "Confirms or rules out the leading cause.",
                                 "citations": cite} for s in cat.get("first_checks", [])],
        "monitoring": [{"what": f"{where} in every new capture",
                        "trigger": f"{inc['fault_title']} detected again, or a change in its severity"}],
        "operational_impact": _impact(inc),
        "caveats": [*octx.get("limitations", []),
                    "Generated offline from the fault catalogue and the evidence checks; no language model was used."],
    }


# --------------------------------------------------------------------------- entry


def validate_citations(sol: dict, sources: list[dict]) -> dict:
    """Remove citations that do not refer to a provided source; report what was removed."""
    valid = {s["sid"] for s in sources}
    unknown, uncited = [], 0
    for key in ("root_causes", "immediate_actions", "investigation_steps"):
        for item in sol.get(key, []):
            bad = [c for c in item.get("citations", []) if c not in valid]
            unknown += bad
            item["citations"] = [c for c in item.get("citations", []) if c in valid]
            uncited += not item["citations"]
    return {"unknown_citations_removed": sorted(set(unknown)), "items_without_citation": uncited}


def advise(inc: dict, cfg: Config, mode: str = "auto", retriever: Retriever | None = None,
           orbits=None, client=None, write: bool = True) -> dict:
    """Produce (and save) a solution for one incident. ``mode``: auto | llm (Claude) | gemini | offline.

    In ``auto`` mode a failed Claude or Gemini call falls back to the offline generator (the reason
    is kept in ``meta``); an explicitly chosen mode raises the error instead."""
    import pandas as pd

    retriever = retriever or build_index(cfg)
    if orbits is None:
        orbits = pd.read_parquet(cfg.processed_dir / "orbits.parquet")
    sources = retrieve_sources(inc, retriever, (cfg.get("advisor", {}) or {}).get("top_k", 6))
    octx = orbit_context(inc["orbit_id"], orbits)
    if mode == "auto":
        used, why = ("llm", "client given") if client is not None else auto_writer(cfg)
    else:
        used, why = mode, f"{mode} requested"
    meta: dict = {}
    try:
        if used == "llm":
            sol, meta = generate_llm(inc, sources, octx, cfg, client=client)
        elif used == "gemini":
            sol, meta = generate_gemini(inc, sources, octx, cfg)
    except Exception as e:  # noqa: BLE001  any writer failure must not stop the app in auto mode
        we = explain_error(e, used)
        if mode != "auto":
            raise we from e
        meta = {"reason": f"{WRITER_LABELS[used]} failed, used the offline generator: {we}",
                "fallback_from": used, "error_title": we.title, "error_fix": we.fix, "error_details": we.details}
        used = "offline"
    if used == "offline":
        sol = generate_offline(inc, sources, octx, cfg)
        meta = meta or {"reason": why if mode == "auto" else "offline requested"}
    check = validate_citations(sol, sources)
    out = {"incident_id": inc["incident_id"], "orbit_id": inc["orbit_id"], "mode": used,
           "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "prompt_hash": hashlib.sha256((_incident_brief(inc) + _sources_block(sources)).encode()).hexdigest()[:12],
           "meta": meta, "orbit_context": octx, "sources": sources, "citation_check": check, "solution": sol}
    if write:
        d = cfg.processed_dir / "solutions"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{inc['incident_id']}__{used}.json").write_text(json.dumps(out, indent=2, default=float))
    return out


def load_incidents(cfg: Config) -> list[dict]:
    p = cfg.processed_dir / "incidents" / "incidents.jsonl"
    return [json.loads(line) for line in p.read_text().splitlines()]


__all__ = ["SOLUTION_SCHEMA", "WRITER_LABELS", "WriterError", "advise", "explain_error", "auto_writer", "check_solution", "gemini_status",
           "generate_gemini", "generate_llm", "generate_offline", "llm_status", "load_incidents",
           "retrieve_sources", "validate_citations", "Passage"]
