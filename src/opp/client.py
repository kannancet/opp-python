"""A dependency-free client for an OPP Engine query server (`opp-engine serve --http`).

    from opp.client import EngineClient
    eng = EngineClient("http://127.0.0.1:8765", token="change-me")
    result = eng.check("Email jane@example.com about CE-123456", destination="external_ai")
    if result["verdict"] in ("block", "review"):
        ...
    send(result["safe_content"])

Run the engine next to the agent: the content you send to `check` is the data being checked.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

from .core import DESTINATIONS, OppError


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

    def check(self, content, destination="external_ai", dataset=None):
        """Verdict, findings and safe content for text, a record or a list of records."""
        if destination not in DESTINATIONS:
            raise OppError(f"unknown destination {destination}; use one of {DESTINATIONS}")
        return self._request("POST", "/v1/check", {"content": content, "destination": destination, "dataset": dataset})

    def explain(self, query):
        """What the privacy model records about a field, value, class or concept."""
        return self._request("GET", "/v1/explain", query={"q": query})

    def classes(self, group=None):
        """Classes and concepts the organization tracks."""
        return self._request("GET", "/v1/classes", query={"group": group})

    def model(self):
        """The loaded privacy model (it never contains data values)."""
        return self._request("GET", "/v1/model")

    def health(self):
        return self._request("GET", "/healthz")
