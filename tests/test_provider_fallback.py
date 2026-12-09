"""Una pregunta se hace ENTERA con un solo proveedor (sin red: `llm.call` es de mentira).

Lo que pasaba en Vercel: Groq daba 429 a mitad de una pregunta larga, el arnés le pasaba la conversación a medias a
Gemini, Gemini la rechazaba (tool_calls de otro modelo, sin thought_signature) y la web decía «ningún modelo contesta».
"""

import json

import pytest

from core import agent, llm


def tool_turn(model):
    return {"message": {"content": "", "tool_calls": [{"id": "c1", "type": "function", "function": {
        "name": "calculate", "arguments": json.dumps({"expression": "2*21"})}}]},
        "model": model, "input_tokens": 1, "output_tokens": 1}


def text_turn(model, text="Son 42."):
    return {"message": {"content": text}, "model": model, "input_tokens": 1, "output_tokens": 1}


@pytest.fixture
def providers(monkeypatch):
    monkeypatch.delenv("SELF_URL", raising=False)
    monkeypatch.setattr(llm, "available_providers", lambda first=None: ["groq", "gemini"])
    monkeypatch.setattr(llm.time, "sleep", lambda _s: None)
    calls = []
    return calls


def test_question_restarts_from_scratch_with_the_next_provider(monkeypatch, providers):
    def call(provider, messages, tools=None):
        providers.append((provider, len(messages)))
        if provider == "groq":
            if len(messages) > 2:   # segunda vuelta: Groq se queda sin tokens a mitad de la pregunta
                raise llm.ProviderUnavailable("api.groq.com respondió 413: Request too large")
            return tool_turn("gpt-oss")
        return tool_turn("gemini") if len(messages) == 2 else text_turn("gemini")
    monkeypatch.setattr(llm, "call", call)
    r = agent.run("¿Cuánto es 2 por 21?")
    assert r["verified"] and r["model"] == "gemini"
    # Gemini empieza desde la pregunta (2 mensajes): nunca recibe la conversación a medias de Groq.
    assert [c for c in providers if c[0] == "gemini"][0] == ("gemini", 2)


def test_short_429_waits_and_retries_the_same_provider(monkeypatch, providers):
    failed = []

    def call(provider, messages, tools=None):
        providers.append(provider)
        if not failed:
            failed.append(1)
            raise llm.ProviderUnavailable("api.groq.com respondió 429: Please try again in 2.5s")
        return text_turn("gpt-oss", "Hola.")
    monkeypatch.setattr(llm, "call", call)
    assert agent.run("Hola")["model"] == "gpt-oss"
    assert providers == ["groq", "groq"]


def test_long_429_goes_to_the_next_provider():
    assert llm.retry_after(llm.ProviderUnavailable("respondió 429: Please try again in 1m30s")) is None
    assert llm.retry_after(llm.ProviderUnavailable("respondió 429: Please try again in 6.23s")) == pytest.approx(6.23)
    assert llm.retry_after(llm.ProviderUnavailable("respondió 503: overloaded")) is None


def test_all_providers_failing_raises(monkeypatch, providers):
    def call(provider, messages, tools=None):
        raise llm.ProviderUnavailable(f"{provider} caído")
    monkeypatch.setattr(llm, "call", call)
    with pytest.raises(RuntimeError, match="Ningún LLM contesta"):
        agent.run("Hola")
