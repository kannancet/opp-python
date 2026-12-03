"""A dependency-free client for an OPP Engine query server (`opp-engine serve --http`).

    from opp.client import EngineClient
    eng = EngineClient("http://127.0.0.1:8765", token="change-me")
    result = eng.check("Email jane@example.com about CE-123456", destination="external_ai")
    if result["verdict"] in ("block", "review"):
        ...
    send(result["safe_content"])

A registry destination, the mode it will be reached through and the purpose of the request (OPP 0.2):

    result = eng.check(record, destination="hosted-llm", mode="confidential", purpose="medical_analysis")
    for duty in obligations(result):          # e.g. enforce_mode, check_output: fulfil each before sending
        ...

Run the engine next to the agent: the content you send to `check` is the data being checked.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

from .core import OppError


class EngineError(OppError):
    """The engine returned an error or could not be reached."""


class EngineClient:
    def __init__(self, base_url="http://127.0.0.1:8765", token=None, timeout=10.0):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _request(self, method, path, body=None, query=None):
        url = self.base_url + path
        if query:
            url += "?" + urllib.parse.urlencode({k: v for k, v in query.items() if v is not None})
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Accept", "application/json")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode() or "null")
        except urllib.error.HTTPError as e:
            raise EngineError(f"{method} {path}: HTTP {e.code}: {e.read().decode(errors='replace')[:300]}") from None
        except urllib.error.URLError as e:
            raise EngineError(f"{method} {path}: {e.reason}") from None

    def check(self, content, destination="external_ai", dataset=None, mode=None, purpose=None, stage=None):
        """Verdict, findings, safe content and the decision for text, a record or a list of records.

        `destination` is a category or an id from the engine's destination registry; `mode` names the way
        that destination will process the content. `stage` is "input", "output" or "tool_call". This client
        tells the engine it handles obligations: read them with `obligations(result)` and fulfil each one."""
        if not destination or not isinstance(destination, str):
            raise OppError(f"unknown destination {destination}")
        body = {"content": content, "destination": destination, "dataset": dataset, "mode": mode,
                "purpose": purpose, "stage": stage, "obligations_supported": True}
        return self._request("POST", "/v1/check", {k: v for k, v in body.items() if v is not None or k == "dataset"})

    def explain(self, query):
        """What the privacy model records about a field, value, class or concept.

        Sent in the request body, so the value asked about does not reach a server access log."""
        return self._request("POST", "/v1/explain", {"query": query})

    def classes(self, group=None):
        """Classes and concepts the organization tracks."""
        return self._request("GET", "/v1/classes", query={"group": group})

    def model(self):
        """The loaded privacy model (it never contains data values)."""
        return self._request("GET", "/v1/model")

    def health(self):
        return self._request("GET", "/healthz")


def obligations(result):
    """The obligations of a check result: what the sender must do before the content goes out."""
    return list((result.get("decision") or {}).get("obligations", []))
