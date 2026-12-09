"""Tests sin red ni tokens: el agente corre con un modelo de mentira.

Comprobad que pillan algo: romped a propósito una línea (p. ej. quitad la llamada a verify en core/agent.py) y
mirad que alguno se pone en rojo (sesión 7: «hay tests que no cazan nada»).
"""

import json

import pytest
from fastapi.testclient import TestClient

from app import app
from core import a2a_client, agent, llm, mcp_client, rate_limit, reviewer, tools, verify

client = TestClient(app)


@pytest.fixture(autouse=True)
def no_real_llm(monkeypatch):
    """Ningún test llama a un LLM de verdad, aunque haya claves en .env: el revisor solo revisa con código."""
    monkeypatch.setattr(reviewer, "default_chat", lambda: None)
    monkeypatch.delenv("A2A_TOKEN", raising=False)
    monkeypatch.delenv("REVIEWER", raising=False)
    rate_limit.reset()


# ---------- verify ----------

def test_extract_numbers_normalizes_formats():
    assert verify.extract_numbers("3,25 y 3.25 y 19.336,30 y 2,50") == ["3,25", "3,25", "19336,3", "2,5"]


def test_unsupported_numbers_accepts_roundings_and_flags_invented_ones():
    sources = ['{"result": 6.585613}']
    assert verify.unsupported_numbers("Ha subido un 6,59 %", sources) == []
    assert verify.unsupported_numbers("Ha subido un 8 %", sources) == ["8"]


def test_ambiguous_point_is_accepted_if_either_reading_is_backed():
    # «3.071 %» con punto decimal (como escribe gpt-oss) y el tipo de la subasta en la herramienta: vale.
    assert verify.unsupported_numbers("El tipo medio fue 3.071 %", ['{"rate_pct": 3.071}']) == []
    # «10.000 €» en español (miles) y 10000 en la herramienta: también vale.
    assert verify.unsupported_numbers("Con 10.000 €", ['{"amount": 10000}']) == []
    # Ninguna de las dos lecturas tiene respaldo: se señala, en su lectura española.
    assert verify.unsupported_numbers("Pagas 9.999 €", ['{"amount": 10000}']) == ["9999"]


def test_analyst_is_told_to_look_before_saying_it_cannot_check():
    assert "get_metric()" in agent.SYSTEM_PROMPT and "No he podido comprobar" in agent.SYSTEM_PROMPT


# ---------- tools ----------

def test_calculate_is_exact_and_does_not_run_code():
    assert json.loads(tools.run("calculate", {"expression": "(105.2 - 98.7) / 98.7 * 100"}))[
        "result"] == pytest.approx(6.585613, abs=1e-6)
    assert "error" in json.loads(tools.run("calculate", {"expression": "__import__('os')"}))


def test_unknown_tool_returns_error_to_the_model():
    assert "error" in json.loads(tools.run("does_not_exist", {}))


def test_get_metric_reads_the_panel():
    keys = json.loads(tools.run("get_metric", {}))["keys"]
    assert keys
    assert "value" in json.loads(tools.run("get_metric", {"key": keys[0]}))


# ---------- agent with a fake model ----------

def scripted(*messages):
    """A fake `chat` that returns the given messages in order."""
    queue = list(messages)

    def chat(_messages, _tools=None):
        return {"message": queue.pop(0), "model": "fake", "input_tokens": 10, "output_tokens": 5}
    return chat


def tool_call(name, arguments):
    return {"content": "", "tool_calls": [{"id": "c1", "type": "function",
                                           "function": {"name": name, "arguments": json.dumps(arguments)}}]}


def test_agent_uses_a_tool_and_verifies():
    r = agent.run("¿Cuánto es 2 por 21?", scripted(
        tool_call("calculate", {"expression": "2*21"}),
        {"content": "Son 42."}))
    assert r["verified"] and r["answer"] == "Son 42."
    assert [s["type"] for s in r["steps"]] == ["tool", "answer"]
    assert r["tokens"] == {"input": 20, "output": 10}


def test_agent_flags_invented_number_if_it_insists():
    r = agent.run("¿Cuánto es?", scripted({"content": "Son 999."}, {"content": "Insisto: 999."}))
    assert not r["verified"] and r["unsupported_numbers"] == ["999"]


def test_agent_fixes_answer_after_warning():
    r = agent.run("¿Cuánto es 2 por 21?", scripted(
        {"content": "Son 43."}, tool_call("calculate", {"expression": "2*21"}), {"content": "Son 42."}))
    assert r["verified"]


def test_agent_pushes_back_tool_call_written_as_text():
    # Lo que hizo gpt-oss en Vercel: escribió {"tool": "today"} en la respuesta en vez de llamar a la herramienta.
    r = agent.run("¿Qué día es hoy?", scripted(
        {"content": 'Lo consulto:\n```json\n{"tool": "today", "params": {}}\n```'},
        tool_call("today", {}),
        {"content": "Hoy es el día que dice la herramienta."}))
    assert [s["type"] for s in r["steps"]] == ["warning", "tool", "answer"]
    assert r["verified"]


def test_agent_marks_unverified_if_it_keeps_writing_the_call():
    written = {"content": '{"tool": "today"}'}
    r = agent.run("¿Qué día es hoy?", scripted(written, written))
    assert not r["verified"]


def test_agent_forwards_tool_calls_untouched():
    # Gemini 3 mete una thought_signature en cada tool_call; si no se devuelve igual, la API rechaza la vuelta.
    seen = []
    signed = tool_call("today", {})
    signed["tool_calls"][0]["extra_content"] = {"google": {"thought_signature": "sig"}}
    queue = [signed, {"content": "Hecho."}]

    def chat(messages, _tools=None):
        seen.append([dict(m) for m in messages])
        return {"message": queue.pop(0), "model": "fake", "input_tokens": 0, "output_tokens": 0}

    agent.run("¿Qué día es hoy?", chat)
    assistant = next(m for m in seen[1] if m["role"] == "assistant")
    assert assistant["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "sig"


def test_agent_respects_step_budget():
    r = agent.run("?", scripted(*[tool_call("today", {})] * 3), max_steps=3)
    assert r["incomplete"] and not r["verified"]


# ---------- agent over MCP ----------

def through_testclient(monkeypatch):
    """The agent talks MCP to our own /mcp over the FastAPI TestClient: the real protocol, without network."""
    sent = []

    def post(url, body, headers):
        sent.append(body["method"])
        return client.post(url.replace("http://self", ""), json=body, headers=headers).json()
    monkeypatch.setenv("SELF_URL", "http://self/")
    monkeypatch.setattr(mcp_client, "post", post)
    return sent


def test_agent_calls_tools_over_mcp(monkeypatch):
    sent = through_testclient(monkeypatch)
    r = agent.run("¿Cuánto es 2 por 21?", scripted(
        tool_call("calculate", {"expression": "2*21"}),
        {"content": "Son 42."}))
    assert sent == ["tools/list", "tools/call"]
    assert r["verified"]
    assert [(d["protocol"], d["method"]) for d in r["dialogue"]] == [("MCP", "tools/list"), ("MCP", "tools/call")]
    assert r["steps"][0]["protocol"] == "MCP" and json.loads(r["steps"][0]["output"])["result"] == 42


def test_mcp_error_goes_back_to_the_model(monkeypatch):
    through_testclient(monkeypatch)
    called = mcp_client.call_tool("does_not_exist", {})
    assert called["protocol"] == "MCP" and "error" in json.loads(called["output"])


def test_agent_falls_back_to_local_and_says_so(monkeypatch):
    monkeypatch.setenv("SELF_URL", "http://self")

    def down(url, body, headers):
        raise RuntimeError("self no responde")
    monkeypatch.setattr(mcp_client, "post", down)
    r = agent.run("¿Cuánto es 2 por 21?", scripted(
        tool_call("calculate", {"expression": "2*21"}),
        {"content": "Son 42."}))
    assert r["verified"]
    assert {d["protocol"] for d in r["dialogue"]} == {"local (MCP falló)"}


def test_without_self_url_tools_run_locally(monkeypatch):
    monkeypatch.delenv("SELF_URL", raising=False)
    r = agent.run("¿Cuánto es 2 por 21?", scripted(
        tool_call("calculate", {"expression": "2*21"}),
        {"content": "Son 42."}))
    assert {d["protocol"] for d in r["dialogue"]} == {"local"}


def test_timing_separates_model_from_messages(monkeypatch):
    through_testclient(monkeypatch)
    r = agent.run("¿Cuánto es 2 por 21?", scripted(
        tool_call("calculate", {"expression": "2*21"}),
        {"content": "Son 42."}))
    timing = r["timing"]
    assert timing["transport_seconds"] == pytest.approx(sum(d["seconds"] for d in r["dialogue"]), abs=1e-3)
    assert timing["model_seconds"] + timing["transport_seconds"] <= timing["total_seconds"] + 1e-3


# ---------- A2A: analyst -> reviewer ----------

def a2a_send(data, request_id="1"):
    message = {"role": "user", "messageId": "m1", "kind": "message",
               "parts": [{"kind": "text", "text": "Revisa esto."}, {"kind": "data", "data": data}]}
    return client.post("/a2a", json={"jsonrpc": "2.0", "id": request_id, "method": "message/send",
                                     "params": {"message": message}}).json()


def verdict_of(response):
    task = response["result"]
    assert task["kind"] == "task" and task["status"]["state"] == "completed"
    return task["artifacts"][0]["parts"][0]["data"]


def test_agent_card_describes_the_reviewer():
    card = client.get("/.well-known/agent-card.json").json()
    assert card["url"].endswith("/a2a") and card["skills"][0]["id"] == "review_answer"


def test_reviewer_approves_numbers_backed_by_evidence():
    evidence = [{"tool": "calculate", "arguments": {"expression": "2*21"}, "output": '{"result": 42}'}]
    verdict = verdict_of(a2a_send({"question": "¿2 por 21?", "answer": "Son 42.", "evidence": evidence}))
    assert verdict["verdict"] == "approved" and verdict["objections"] == [] and verdict["checked_by"] == ["code"]


def test_reviewer_objects_to_invented_numbers():
    verdict = verdict_of(a2a_send({"question": "¿2 por 21?", "answer": "Son 43.", "evidence": []}))
    assert verdict["verdict"] == "objections" and verdict["objections"][0]["claim"] == "43"


def test_a2a_rejects_message_without_proposal_and_unknown_methods():
    bad = client.post("/a2a", json={"jsonrpc": "2.0", "id": 1, "method": "message/send",
                                    "params": {"message": {"parts": [{"kind": "text", "text": "hola"}]}}}).json()
    assert bad["error"]["code"] == -32602
    unknown = client.post("/a2a", json={"jsonrpc": "2.0", "id": 2, "method": "nope"}).json()
    assert unknown["error"]["code"] == -32601


def test_reviewer_llm_adds_objections_the_code_cannot_see():
    proposal = {"question": "¿Cuánto me queda?", "answer": "Te quedan 200 € netos.",
                "evidence": [{"tool": "net_return", "output": {"gross": 200, "net": 162}}]}
    r = reviewer.review(proposal, scripted({"content": '{"verdict": "objections", "objections": '
                                                       '[{"claim": "200 € netos", "reason": "200 es el bruto"}]}'}))
    assert r["verdict"] == "objections" and r["checked_by"] == ["code", "llm"]
    assert r["objections"] == [{"claim": "200 € netos", "reason": "200 es el bruto"}]


def test_reviewer_llm_can_recalculate_with_tools(monkeypatch):
    monkeypatch.delenv("SELF_URL", raising=False)
    proposal = {"question": "¿2 por 21?", "answer": "Son 42.", "evidence": [{"tool": "calculate", "output": '{"result": 42}'}]}
    seen = []
    replies = [tool_call("calculate", {"expression": "2*21"}), {"content": '{"verdict": "approved", "objections": []}'}]

    def chat(messages, _tools=None):
        seen.append(messages[-1])
        return {"message": replies.pop(0), "model": "fake", "input_tokens": 0, "output_tokens": 0}
    r = reviewer.review(proposal, chat)
    assert r["verdict"] == "approved" and r["model"] == "fake"
    assert seen[-1]["role"] == "tool" and json.loads(seen[-1]["content"])["result"] == 42


def test_reviewer_falls_back_to_code_if_llm_answer_is_not_json():
    r = reviewer.review({"question": "q", "answer": "Son 43.", "evidence": []}, scripted({"content": "Me parece bien"}))
    assert r["checked_by"] == ["code"] and r["objections"][0]["claim"] == "43"


def test_reviewer_starts_with_another_provider(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.setenv("GEMINI_API_KEY", "y")
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert llm.available_providers() == ["groq", "gemini"]
    assert llm.available_providers(first="gemini") == ["gemini", "groq"]


def test_a2a_token_is_required_when_set(monkeypatch):
    monkeypatch.setenv("A2A_TOKEN", "secret")
    body = {"jsonrpc": "2.0", "id": 1, "method": "tasks/get"}
    assert client.post("/a2a", json=body).status_code == 401
    assert client.post("/a2a", json=body, headers={"Authorization": "Bearer secret"}).status_code == 200


def test_a2a_failure_does_not_leak_details(monkeypatch):
    from core import a2a_server

    def fail(_proposal):
        raise RuntimeError("groq: 401 Invalid API Key")
    response = a2a_server.handle({"jsonrpc": "2.0", "id": 1, "method": "message/send", "params": {"message": {
        "parts": [{"kind": "data", "data": {"question": "q", "answer": "a"}}]}}}, fail)
    task = response["result"]
    assert task["status"]["state"] == "failed" and "groq" not in json.dumps(task)


# ---------- analyst + reviewer (REVIEWER=on) ----------

def fake_reviewer(*verdicts, model_seconds=0.0, seconds=0.0):
    """A fake reviewer that returns the given verdicts in order and remembers the proposals it got."""
    queue, seen = list(verdicts), []

    def review(proposal):
        seen.append(proposal)
        return {**queue.pop(0), "checked_by": ["code"], "model": "fake-reviewer", "model_seconds": model_seconds,
                "seconds": seconds, "protocol": "A2A", "tokens": {"input": 7, "output": 3}}
    review.seen = seen
    return review


APPROVED = {"verdict": "approved", "objections": []}


def test_reviewer_off_by_default():
    r = agent.run("¿Cuánto es 2 por 21?", scripted(tool_call("calculate", {"expression": "2*21"}), {"content": "Son 42."}))
    assert r["review"] is None and "review" not in [s["type"] for s in r["steps"]]


def test_analyst_sends_answer_and_evidence_to_reviewer():
    review = fake_reviewer(APPROVED)
    r = agent.run("¿Cuánto es 2 por 21?", scripted(
        tool_call("calculate", {"expression": "2*21"}), {"content": "Son 42."}), review=review)
    proposal = review.seen[0]
    assert proposal["answer"] == "Son 42." and proposal["evidence"][0]["output"]["result"] == 42
    assert r["review"]["verdict"] == "approved" and not r["review"]["corrected"]
    assert [s["type"] for s in r["steps"]] == ["tool", "answer", "review"]
    assert [(d["from"], d["to"], d["method"]) for d in r["dialogue"][-2:]] == [
        ("analyst", "reviewer", "message/send"), ("reviewer", "analyst", "result")]
    assert r["tokens"] == {"input": 27, "output": 13}


def test_analyst_corrects_once_after_objections():
    review = fake_reviewer({"verdict": "objections", "objections": [{"claim": "42 netos", "reason": "es bruto"}]})
    r = agent.run("¿Cuánto es 2 por 21?", scripted(
        tool_call("calculate", {"expression": "2*21"}),
        {"content": "Son 42 netos."},
        {"content": "Son 42 brutos."}), review=review)
    assert len(review.seen) == 1
    assert r["answer"] == "Son 42 brutos." and r["review"]["corrected"]


def test_timing_does_not_count_reviewer_model_as_transport():
    r = agent.run("¿Cuánto es 2 por 21?", scripted(
        tool_call("calculate", {"expression": "2*21"}), {"content": "Son 42."}),
        review=fake_reviewer(APPROVED, model_seconds=5.0, seconds=5.2))
    assert r["timing"]["model_seconds"] >= 5.0
    assert r["timing"]["transport_seconds"] == pytest.approx(0.2, abs=0.05)


def test_reviewer_over_a2a_end_to_end(monkeypatch):
    """REVIEWER=on: the analyst talks MCP to /mcp and A2A to /a2a (with the token), all through the TestClient."""
    sent = through_testclient(monkeypatch)
    monkeypatch.setenv("REVIEWER", "on")
    monkeypatch.setenv("A2A_TOKEN", "secret")

    def post(url, body, headers):
        sent.append(body["method"])
        return client.post(url.replace("http://self", ""), json=body, headers=headers).json()
    monkeypatch.setattr(a2a_client, "post", post)
    r = agent.run("¿Cuánto es 2 por 21?", scripted(
        tool_call("calculate", {"expression": "2*21"}), {"content": "Son 42."}))
    assert "message/send" in sent
    assert r["review"]["protocol"] == "A2A" and r["review"]["verdict"] == "approved"


def test_a2a_falls_back_to_local_review_and_says_so(monkeypatch):
    monkeypatch.setenv("SELF_URL", "http://self")
    monkeypatch.setattr(mcp_client, "post", lambda *a: {"result": {"tools": tools.as_mcp()}})

    def down(url, body, headers):
        raise RuntimeError("self no responde")
    monkeypatch.setattr(a2a_client, "post", down)
    verdict = a2a_client.send_for_review({"question": "q", "answer": "Son 43.", "evidence": []})
    assert verdict["protocol"] == "local (A2A falló)" and verdict["verdict"] == "objections"


# ---------- API and MCP ----------

def mcp(method, params=None, request_id=1):
    message = {"jsonrpc": "2.0", "method": method, **({"params": params} if params else {})}
    if request_id is not None:
        message["id"] = request_id
    return client.post("/mcp", json=message)


def test_health_and_panel():
    assert client.get("/api/health").json()["ok"]
    assert client.get("/api/panel").json()["metrics"]


def test_mcp_initialize_list_call():
    r = mcp("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                           "clientInfo": {"name": "test", "version": "0"}}).json()
    assert r["result"]["capabilities"]["tools"] is not None
    assert mcp("notifications/initialized", request_id=None).status_code == 202
    names = [t["name"] for t in mcp("tools/list").json()["result"]["tools"]]
    assert {"today", "calculate", "get_metric"} <= set(names)
    result = mcp("tools/call", {"name": "calculate", "arguments": {"expression": "1+1"}}).json()["result"]
    assert json.loads(result["content"][0]["text"])["result"] == 2 and not result["isError"]


def test_mcp_unknown_method():
    assert mcp("does/not_exist").json()["error"]["code"] == -32601


def test_ask_validates_and_rate_limits(monkeypatch):
    rate_limit.reset()
    assert client.post("/api/ask", json={"question": ""}).status_code == 400
    monkeypatch.setattr(agent, "run", lambda q: {"answer": "ok", "verified": True})
    codes = [client.post("/api/ask", json={"question": "hola"}).status_code
             for _ in range(rate_limit.PER_MINUTE + 1)]
    assert codes[-1] == 429 and codes[0] == 200
    rate_limit.reset()


def test_ask_does_not_leak_provider_errors(monkeypatch):
    rate_limit.reset()

    def fail(_question):
        raise RuntimeError("groq: api.groq.com respondió 401: Invalid API Key")
    monkeypatch.setattr(agent, "run", fail)
    r = client.post("/api/ask", json={"question": "hola"})
    assert r.status_code == 503 and "groq" not in r.json()["error"]
    rate_limit.reset()
