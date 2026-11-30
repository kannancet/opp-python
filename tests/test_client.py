"""EngineClient against a tiny local HTTP server that mimics OPP Engine."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from opp.client import EngineClient, EngineError


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Authorization") != "Bearer t0k":
            return self._send(401, {"detail": "missing or wrong bearer token"})
        if self.path == "/healthz":
            return self._send(200, {"ok": True, "model": "acme"})
        if self.path.startswith("/v1/explain?q=CE-1"):
            return self._send(200, {"query": "CE-1", "matches": []})
        return self._send(404, {"detail": "not found"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self._send(200, {"verdict": "pseudonymize", "destination": body["destination"], "findings": [], "safe_content": "<EMAIL_1>"})


@pytest.fixture()
def url():
    srv = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_check_and_explain(url):
    c = EngineClient(url, token="t0k")
    assert c.health()["ok"] is True
    r = c.check("jane@example.com", destination="partner")
    assert r["verdict"] == "pseudonymize" and r["destination"] == "partner"
    assert c.explain("CE-1")["query"] == "CE-1"


def test_errors(url):
    with pytest.raises(EngineError, match="401"):
        EngineClient(url).health()
    with pytest.raises(Exception, match="unknown destination"):
        EngineClient(url, token="t0k").check("x", destination="moon")
