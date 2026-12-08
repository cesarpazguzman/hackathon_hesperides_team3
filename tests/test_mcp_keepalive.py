"""El cliente MCP reutiliza la conexión (el extra de velocidad, C). Con un servidor HTTP en 127.0.0.1: sin red.

Lo que se comprueba: varios mensajes van por UNA conexión; si el servidor la cierra sin avisar, el siguiente mensaje
llega igual (se repite una vez con otra), y los errores HTTP salen como antes (los de 5xx, como ProviderUnavailable).
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from core import llm, mcp_client


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"   # keep-alive, como Vercel
    connections = 0
    status = 200
    hang_up_after_reply = False     # cerrar el socket sin avisar al cliente (una conexión que caduca)

    def setup(self):
        type(self).connections += 1
        super().setup()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        payload = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": {"echo": body["method"]}}).encode()
        self.send_response(self.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)
        if self.hang_up_after_reply:
            self.close_connection = True

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    Handler.connections, Handler.status, Handler.hang_up_after_reply = 0, 200, False
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}/mcp"
    httpd.shutdown()
    httpd.server_close()
    mcp_client._connections.__dict__.clear()


def message(method):
    return {"jsonrpc": "2.0", "id": 1, "method": method}


def test_several_messages_share_one_connection(server):
    for method in ("tools/list", "tools/call", "tools/call"):
        assert mcp_client.post(server, message(method), {})["result"]["echo"] == method
    assert Handler.connections == 1


def test_a_connection_closed_by_the_server_is_replaced_once(server):
    Handler.hang_up_after_reply = True
    assert mcp_client.post(server, message("tools/list"), {})["result"]["echo"] == "tools/list"
    assert mcp_client.post(server, message("tools/call"), {})["result"]["echo"] == "tools/call"
    assert Handler.connections == 2


def test_server_errors_keep_their_meaning(server):
    Handler.status = 503
    with pytest.raises(llm.ProviderUnavailable):
        mcp_client.post(server, message("tools/list"), {})
    Handler.status = 401
    with pytest.raises(RuntimeError) as error:
        mcp_client.post(server, message("tools/list"), {})
    assert not isinstance(error.value, llm.ProviderUnavailable)
