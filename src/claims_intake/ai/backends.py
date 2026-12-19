"""LLM backend abstraction (Phase 4).

One interface, three interchangeable providers:

* ``TemplateBackend`` — no network, no key. Builds text deterministically from the
  facts it is given. It is the safe default and can never hallucinate (it only
  arranges values it was handed).
* ``GeminiBackend`` — Google Gen AI SDK (``google-genai``). Activates when
  ``ai_backend=gemini`` and a key is set.
* ``OllamaBackend`` — a local model server (no external calls).

Callers depend only on ``LLMBackend.generate(prompt, system)`` and never on which
provider is active, so switching is a config change.
"""
from __future__ import annotations

from typing import Protocol

from claims_intake.common.logging import get_logger
from claims_intake.config import Settings, get_settings

log = get_logger(__name__)


class LLMBackend(Protocol):
    name: str
    def generate(self, prompt: str, *, system: str | None = None) -> str: ...


class TemplateBackend:
    """Deterministic, offline. ``generate`` is unused for narrative (the narrative
    module builds template text directly); present so the interface is uniform."""
    name = "template"

    def generate(self, prompt: str, *, system: str | None = None) -> str:
        # The template narrative path does not call an LLM; if something does call
        # generate() under the template backend, we return an explicit marker rather
        # than inventing content.
        return "[template-backend: no generative text produced]"


class GroqBackend:
    """Groq via its OpenAI-compatible endpoint (free tier, no credit card).

    Uses the ``openai`` client library pointed at Groq's base URL, so the same class
    would also work with any other OpenAI-compatible provider by changing the base URL.
    """
    name = "groq"

    def __init__(self, settings: Settings):
        if not settings.groq_api_key:
            raise RuntimeError("CLAIMS_GROQ_API_KEY is not set")
        try:
            import openai  # noqa: F401
        except ImportError as e:
            raise RuntimeError("openai client not installed. `pip install openai`") from e
        import openai
        self._client = openai.OpenAI(api_key=settings.groq_api_key,
                                     base_url=settings.groq_base_url)
        self._model = settings.groq_model
        self._max_retries = 5
        self._backoff_base = 2.0

    def generate(self, prompt: str, *, system: str | None = None) -> str:
        import time
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        last_err: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                resp = self._client.chat.completions.create(
                    model=self._model, messages=messages,
                    temperature=0.2, max_tokens=400)
                return (resp.choices[0].message.content or "").strip()
            except Exception as e:  # noqa: BLE001
                last_err = e
                msg = str(e).lower()
                if any(c in msg for c in ("429", "rate limit", "too many requests",
                                          "503", "502", "500", "overloaded")):
                    wait = min(self._backoff_base * (2 ** attempt), 30.0)
                    log.warning("Groq rate-limited (attempt %d/%d); backing off %.1fs",
                                attempt + 1, self._max_retries, wait)
                    time.sleep(wait)
                    continue
                raise
        raise RuntimeError(f"Groq failed after {self._max_retries} retries: {last_err}")


class GeminiBackend:
    """Google Gemini via the google-genai SDK."""
    name = "gemini"

    def __init__(self, settings: Settings):
        if not settings.gemini_api_key:
            raise RuntimeError("CLAIMS_GEMINI_API_KEY is not set")
        try:
            from google import genai  # noqa: F401
        except ImportError as e:
            raise RuntimeError("google-genai not installed. `pip install google-genai`") from e
        from google import genai
        self._genai = genai
        self._client = genai.Client(api_key=settings.gemini_api_key)
        self._model = settings.gemini_model
        self._max_retries = 5
        self._backoff_base = 2.0        # seconds; grows 2,4,8,16,30 (capped)

    def generate(self, prompt: str, *, system: str | None = None) -> str:
        import time
        from google.genai import types
        cfg = types.GenerateContentConfig(
            system_instruction=system, temperature=0.2, max_output_tokens=400)

        last_err: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                resp = self._client.models.generate_content(
                    model=self._model, contents=prompt, config=cfg)
                return (resp.text or "").strip()
            except Exception as e:  # noqa: BLE001
                last_err = e
                msg = str(e).lower()
                # only back off + retry on transient rate-limit / server errors
                if any(code in msg for code in ("429", "too many requests", "resource_exhausted",
                                                "503", "unavailable", "500")):
                    wait = min(self._backoff_base * (2 ** attempt), 30.0)
                    log.warning("Gemini rate-limited (attempt %d/%d); backing off %.1fs",
                                attempt + 1, self._max_retries, wait)
                    time.sleep(wait)
                    continue
                raise                                  # non-transient -> surface immediately
        raise RuntimeError(f"Gemini failed after {self._max_retries} retries: {last_err}")


class OllamaBackend:
    """Local Ollama server (no external network)."""
    name = "ollama"

    def __init__(self, settings: Settings):
        self._host = settings.ollama_host.rstrip("/")
        self._model = settings.ollama_model

    def generate(self, prompt: str, *, system: str | None = None) -> str:
        import json
        import urllib.request
        body = json.dumps({"model": self._model, "prompt": prompt,
                           "system": system or "", "stream": False}).encode()
        req = urllib.request.Request(f"{self._host}/api/generate", data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read()).get("response", "").strip()


def get_backend(settings: Settings | None = None) -> LLMBackend:
    """Return the configured backend, falling back to template on any failure."""
    settings = settings or get_settings()
    choice = (settings.ai_backend or "template").lower()
    try:
        if choice == "groq":
            return GroqBackend(settings)
        if choice == "gemini":
            return GeminiBackend(settings)
        if choice == "ollama":
            return OllamaBackend(settings)
        if choice == "openai":
            log.warning("openai backend not implemented in this build; using template")
            return TemplateBackend()
    except Exception as e:  # noqa: BLE001 — never crash on a misconfigured backend
        log.warning("AI backend '%s' unavailable (%s); falling back to template", choice, e)
        return TemplateBackend()
    return TemplateBackend()
