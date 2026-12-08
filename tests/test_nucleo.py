"""Tests sin red ni tokens: el agente corre con un modelo de mentira.

Comprobad que pillan algo: romped a propósito una línea (p. ej. quitad la llamada a verificar en agente.py) y
mirad que alguno se pone en rojo (sesión 7: «hay tests que no cazan nada»).
"""

import json

import pytest
from fastapi.testclient import TestClient

import agente
import herramientas
import limites
import verificar
from app import app

cliente = TestClient(app)


# ---------- verificar ----------

def test_numeros_normalizados():
    assert verificar.numeros_de("3,25 y 3.25 y 19.336,30 y 2,50") == ["3,25", "3,25", "19336,3", "2,5"]


def test_sin_respaldo_acepta_redondeos_y_senala_inventadas():
    fuentes = ['{"resultado": 6.585613}']
    assert verificar.sin_respaldo("Ha subido un 6,59 %", fuentes) == []
    assert verificar.sin_respaldo("Ha subido un 8 %", fuentes) == ["8"]


# ---------- herramientas ----------

def test_calcular_es_exacto_y_no_ejecuta_codigo():
    assert json.loads(herramientas.ejecutar("calcular", {"expresion": "(105.2 - 98.7) / 98.7 * 100"}))[
        "resultado"] == pytest.approx(6.585613, abs=1e-6)
    assert "error" in json.loads(herramientas.ejecutar("calcular", {"expresion": "__import__('os')"}))


def test_herramienta_desconocida_devuelve_error_al_modelo():
    assert "error" in json.loads(herramientas.ejecutar("no_existe", {}))


def test_dato_lee_el_panel():
    claves = json.loads(herramientas.ejecutar("dato", {}))["claves"]
    assert claves
    assert "valor" in json.loads(herramientas.ejecutar("dato", {"clave": claves[0]}))


# ---------- agente con modelo de mentira ----------

def guion(*mensajes):
    """Un `conversar` falso que devuelve los mensajes en orden."""
    cola = list(mensajes)

    def conversar(_mensajes, _herramientas=None):
        return {"mensaje": cola.pop(0), "modelo": "falso", "tokens_entrada": 10, "tokens_salida": 5}
    return conversar


def llamada(nombre, argumentos):
    return {"content": "", "tool_calls": [{"id": "c1", "type": "function",
                                           "function": {"name": nombre, "arguments": json.dumps(argumentos)}}]}


def test_agente_usa_herramienta_y_verifica():
    r = agente.investigar("¿Cuánto es 2 por 21?", guion(
        llamada("calcular", {"expresion": "2*21"}),
        {"content": "Son 42."}))
    assert r["verificada"] and r["respuesta"] == "Son 42."
    assert [p["tipo"] for p in r["pasos"]] == ["herramienta", "respuesta"]
    assert r["tokens"] == {"entrada": 20, "salida": 10}


def test_agente_devuelve_cifra_inventada_y_la_marca_si_insiste():
    r = agente.investigar("¿Cuánto es?", guion({"content": "Son 999."}, {"content": "Insisto: 999."}))
    assert not r["verificada"] and r["cifras_sin_respaldo"] == ["999"]


def test_agente_corrige_tras_el_aviso():
    r = agente.investigar("¿Cuánto es 2 por 21?", guion(
        {"content": "Son 43."}, llamada("calcular", {"expresion": "2*21"}), {"content": "Son 42."}))
    assert r["verificada"]


def test_agente_devuelve_llamada_escrita_como_texto():
    # Lo que hizo gpt-oss en Vercel: escribió {"tool": "hoy"} en la respuesta en vez de llamar a la herramienta.
    r = agente.investigar("¿Qué día es hoy?", guion(
        {"content": 'Lo consulto:\n```json\n{"tool": "hoy", "params": {}}\n```'},
        llamada("hoy", {}),
        {"content": "Hoy es el día que dice la herramienta."}))
    assert [p["tipo"] for p in r["pasos"]] == ["aviso", "herramienta", "respuesta"]
    assert r["verificada"]


def test_agente_marca_sin_verificar_si_insiste_en_escribir_la_llamada():
    escrita = {"content": '{"tool": "hoy"}'}
    r = agente.investigar("¿Qué día es hoy?", guion(escrita, escrita))
    assert not r["verificada"]


def test_agente_reenvia_tool_calls_intactas():
    # Gemini 3 mete una thought_signature en cada tool_call; si no se devuelve igual, la API rechaza la vuelta.
    vistas = []
    con_firma = llamada("hoy", {})
    con_firma["tool_calls"][0]["extra_content"] = {"google": {"thought_signature": "firma"}}
    cola = [con_firma, {"content": "Hecho."}]

    def conversar(mensajes, _herramientas=None):
        vistas.append([dict(m) for m in mensajes])
        return {"mensaje": cola.pop(0), "modelo": "falso", "tokens_entrada": 0, "tokens_salida": 0}

    agente.investigar("¿Qué día es hoy?", conversar)
    asistente = next(m for m in vistas[1] if m["role"] == "assistant")
    assert asistente["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "firma"


def test_agente_respeta_el_presupuesto():
    r = agente.investigar("?", guion(*[llamada("hoy", {})] * 3), max_pasos=3)
    assert r["incompleta"] and not r["verificada"]


# ---------- API y MCP ----------

def mcp(metodo, params=None, id_=1):
    mensaje = {"jsonrpc": "2.0", "method": metodo, **({"params": params} if params else {})}
    if id_ is not None:
        mensaje["id"] = id_
    return cliente.post("/mcp", json=mensaje)


def test_salud_y_panel():
    assert cliente.get("/api/salud").json()["ok"]
    assert cliente.get("/api/panel").json()["cifras"]


def test_mcp_initialize_list_call():
    r = mcp("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                           "clientInfo": {"name": "test", "version": "0"}}).json()
    assert r["result"]["capabilities"]["tools"] is not None
    assert mcp("notifications/initialized", id_=None).status_code == 202
    nombres = [t["name"] for t in mcp("tools/list").json()["result"]["tools"]]
    assert {"hoy", "calcular", "dato"} <= set(nombres)
    texto = mcp("tools/call", {"name": "calcular", "arguments": {"expresion": "1+1"}}).json()["result"]
    assert json.loads(texto["content"][0]["text"])["resultado"] == 2 and not texto["isError"]


def test_mcp_metodo_desconocido():
    assert mcp("no/existe").json()["error"]["code"] == -32601


def test_preguntar_valida_y_limita(monkeypatch):
    limites.reiniciar()
    assert cliente.post("/api/preguntar", json={"pregunta": ""}).status_code == 400
    monkeypatch.setattr(agente, "investigar", lambda p: {"respuesta": "ok", "verificada": True})
    codigos = [cliente.post("/api/preguntar", json={"pregunta": "hola"}).status_code
               for _ in range(limites.POR_MINUTO + 1)]
    assert codigos[-1] == 429 and codigos[0] == 200
    limites.reiniciar()


def test_preguntar_no_ensena_el_error_del_proveedor(monkeypatch):
    limites.reiniciar()

    def falla(_pregunta):
        raise RuntimeError("groq: api.groq.com respondió 401: Invalid API Key")
    monkeypatch.setattr(agente, "investigar", falla)
    r = cliente.post("/api/preguntar", json={"pregunta": "hola"})
    assert r.status_code == 503 and "groq" not in r.json()["error"]
    limites.reiniciar()
