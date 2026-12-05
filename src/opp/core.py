"""Load, validate and apply OPP documents (spec/spec.md)."""
import json
import re
from functools import lru_cache
from pathlib import Path

import yaml

SPEC_VERSION = "0.2.0.dev0"
SENSITIVITY = ["public", "internal", "confidential", "restricted"]
HANDLING = ["allow", "generalize", "pseudonymize", "redact", "block"]
DESTINATIONS = ["internal", "partner", "external_ai", "public"]
# Strictness order of actions (spec section 5, step 4).
ACTION_ORDER = ["allow", "generalize", "pseudonymize", "redact", "review", "block"]
DEFAULT_RULES = {
    "public": {"internal": "allow", "partner": "allow", "external_ai": "allow", "public": "allow"},
    "internal": {"internal": "allow", "partner": "allow", "external_ai": "allow", "public": "review"},
    "confidential": {"internal": "allow", "partner": "handling", "external_ai": "handling", "public": "block"},
    "restricted": {"internal": "handling", "partner": "block", "external_ai": "block", "public": "block"},
}
# How a destination processes content (spec section 2.6), and how far a capability claim is backed (2.7).
MECHANISMS = ["plaintext", "tee", "fhe", "mpc", "local"]
ASSURANCE = ["asserted", "approved", "verified"]
PLAINTEXT_ACCESS = ["none", "enclave", "provider"]      # who can read the content while it is processed
RETENTION = ["none", "transient", "retained"]
OBLIGATIONS = ["enforce_mode", "no_plaintext_fallback", "check_output", "record_decision", "human_approval"]
VERIFIABLE_EVIDENCE = ("attestation", "client_build")
# The mode assumed when a request names only a destination category: an ordinary API that reads the content.
PLAINTEXT_MODE = {"id": "plaintext", "mechanism": "plaintext", "plaintext_access": "provider",
                  "key_custody": "provider", "retention": "retained", "assurance": "asserted"}


class OppError(ValueError):
    """A document is invalid; the message lists every problem."""


def _data_dir():
    here = Path(__file__).resolve().parent
    for cand in (here / "_data", here.parents[1]):     # installed wheel, or a source checkout
        if (cand / "schema" / "model.schema.json").exists():
            return cand
    raise FileNotFoundError("OPP schemas not found")


@lru_cache(maxsize=None)
def schema(kind):
    """The JSON Schema for 'catalog', 'model', 'presets', 'destinations' or 'decision'."""
    return json.loads((_data_dir() / "schema" / f"{kind}.schema.json").read_text())


def read(src):
    """A document from a path, a YAML/JSON string or a dict."""
    if isinstance(src, dict):
        return src
    p = Path(src) if isinstance(src, Path) or not str(src).lstrip().startswith(("{", "opp:")) else None
    text = p.read_text(encoding="utf-8") if p else src
    doc = yaml.safe_load(text)
    if not isinstance(doc, dict):
        raise OppError("a OPP document must be a mapping")
    return doc


def kind_of(doc):
    if "destinations" in doc:
        return "destinations"
    if "presets" in doc:
        return "presets"
    if "classes" in doc:
        return "catalog"
    if "catalog" in doc:
        return "model"
    raise OppError("not a OPP document: no 'classes' (catalog), 'catalog' (model), 'presets' or 'destinations' "
                   "at the root")


def _minor(version):
    m = re.match(r"(\d+)\.(\d+)", str(version))
    return (int(m.group(1)), int(m.group(2))) if m else None


def _uses_0_2(doc):
    """True when a privacy model uses a field that 0.1 implementations do not know."""
    new = ("id", "purpose", "requires", "obligations", "on_unmet")
    overrides = (doc.get("rules") or {}).get("overrides") or []
    top = ("purposes", "industry", "frameworks", "data_types")
    return any(k in doc for k in top) or any(k in o for o in overrides if isinstance(o, dict) for k in new)


def version_errors(doc, kind=None):
    """Spec section 1.1: reject documents written for a later version, and 0.2 features declared as 0.1."""
    v, mine = _minor(doc.get("opp", "")), _minor(SPEC_VERSION)
    if v is None:
        return ["opp: not a version (expected MAJOR.MINOR...)"]
    if v > mine:
        return [f"opp: written for OPP {doc['opp']}; this implementation supports up to {mine[0]}.{mine[1]}"]
    kind = kind or kind_of(doc)
    if v < (0, 2) and (kind == "destinations" or (kind == "model" and _uses_0_2(doc))):
        return [f"opp: this document uses OPP 0.2 features but declares {doc['opp']}"]
    return []


def schema_errors(doc, kind=None):
    import jsonschema
    kind = kind or kind_of(doc)
    v = jsonschema.Draft202012Validator(schema(kind))
    errs = [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}"
            for e in sorted(v.iter_errors(doc), key=lambda e: list(map(str, e.absolute_path)))]
    return errs + (version_errors(doc, kind) if isinstance(doc.get("opp"), str) else [])


@lru_cache(maxsize=None)
def baseline():
    """The baseline catalog that ships with this version of the standard."""
    return Catalog(read(_data_dir() / "catalog" / "baseline.catalog.yaml"))


class Catalog:
    def __init__(self, doc):
        errs = schema_errors(doc, "catalog")
        groups = {g["id"] for g in doc.get("groups", [])}
        seen = set()
        for c in doc.get("classes", []):
            if c["id"] in seen:
                errs.append(f"classes: duplicate id {c['id']}")
            seen.add(c["id"])
            if c["group"] not in groups:
                errs.append(f"classes/{c['id']}: unknown group {c['group']}")
            elif not c["id"].startswith(c["group"] + "."):
                errs.append(f"classes/{c['id']}: id must start with its group '{c['group']}.'")
            for r in c.get("refs", []):
                if r["source"] not in {s["id"] for s in doc.get("references", [])}:
                    errs.append(f"classes/{c['id']}: unknown reference source {r['source']}")
        if errs:
            raise OppError("; ".join(errs))
        self.doc = doc
        self.name, self.version = doc["name"], doc["version"]
        self.classes = {c["id"]: c for c in doc["classes"]}

    def __contains__(self, cid):
        return cid in self.classes

    def get(self, cid):
        return self.classes[cid]


def stricter(a, b, order):
    return a if order.index(a) >= order.index(b) else b


class Model:
    """A privacy model bound to its catalog, with every id resolved."""

    def __init__(self, doc, catalog=None):
        doc = read(doc)
        errs = schema_errors(doc, "model")
        if errs:
            raise OppError("; ".join(errs))
        self.doc = doc
        self.catalog = catalog or baseline()
        ref = doc["catalog"]
        if ref["name"] != self.catalog.name:
            errs.append(f"catalog: model uses '{ref['name']}', loaded catalog is '{self.catalog.name}'")
        self.settings = {}
        for st in doc.get("classifications", []):
            cid = st["class"]
            if cid not in self.catalog:
                errs.append(f"classifications/{cid}: not a class of the '{self.catalog.name}' catalog")
                continue
            if cid in self.settings:
                errs.append(f"classifications/{cid}: listed more than once")
            base = self.catalog.get(cid)
            if "sensitivity" in st and SENSITIVITY.index(st["sensitivity"]) < SENSITIVITY.index(base["sensitivity"]):
                errs.append(f"classifications/{cid}: sensitivity lower than the catalog's")
            if "handling" in st and HANDLING.index(st["handling"]) < HANDLING.index(base["handling"]):
                errs.append(f"classifications/{cid}: handling less protective than the catalog's")
            self.settings[cid] = st
        self.concepts = {}
        for c in doc.get("concepts", []):
            if c["id"] in self.catalog or c["id"] in self.concepts:
                errs.append(f"concepts/{c['id']}: id already used")
            if c["extends"] not in self.catalog:
                errs.append(f"concepts/{c['id']}: extends unknown class {c['extends']}")
                continue
            base = dict(self.catalog.get(c["extends"]), **{k: v for k, v in self.settings.get(c["extends"], {}).items()
                                                            if k in ("sensitivity", "handling")})
            if "sensitivity" in c and SENSITIVITY.index(c["sensitivity"]) < SENSITIVITY.index(base["sensitivity"]):
                errs.append(f"concepts/{c['id']}: sensitivity lower than {c['extends']}")
            if "handling" in c and HANDLING.index(c["handling"]) < HANDLING.index(base["handling"]):
                errs.append(f"concepts/{c['id']}: handling less protective than {c['extends']}")
            self.concepts[c["id"]] = c
        self.identifiers, self.patterns = {}, {}
        for i in doc.get("identifiers", []):
            if not self.known(i["class"]):
                errs.append(f"identifiers/{i['id']}: unknown class {i['class']}")
            try:
                self.patterns[i["id"]] = re.compile(i["pattern"])
            except re.error as e:
                errs.append(f"identifiers/{i['id']}: invalid pattern ({e})")
            self.identifiers[i["id"]] = i
        for t in doc.get("terms", []):
            if not self.known(t["class"]):
                errs.append(f"terms/{t['term']}: unknown class {t['class']}")
        for s in doc["sources"]:
            if re.search(r"://[^/@\s]*:[^/@\s]*@", s["locator"]):
                errs.append(f"sources/{s['id']}: locator contains credentials")
            for d in s["datasets"]:
                for f in d.get("fields", []):
                    for c in f.get("classes", []):
                        if not self.known(c["class"]):
                            errs.append(f"sources/{s['id']}/{d['name']}/{f['name']}: unknown class {c['class']}")
                    if "identifier" in f and f["identifier"] not in self.identifiers:
                        errs.append(f"sources/{s['id']}/{d['name']}/{f['name']}: unknown identifier {f['identifier']}")
                for c in d.get("topics", []):
                    if not self.known(c["class"]):
                        errs.append(f"sources/{s['id']}/{d['name']}: unknown topic class {c['class']}")
        listed = {f["id"] for f in doc.get("frameworks", [])}
        if len(listed) != len(doc.get("frameworks", [])):
            errs.append("frameworks: duplicate id")
        seen = set()
        for t in doc.get("data_types", []):
            if not self.known(t["class"]):
                errs.append(f"data_types/{t['class']}: unknown class {t['class']}")
            if t["class"] in seen:
                errs.append(f"data_types/{t['class']}: listed more than once")
            seen.add(t["class"])
            for f in t.get("frameworks", []):
                if "frameworks" in doc and f["id"] not in listed:
                    errs.append(f"data_types/{t['class']}: framework '{f['id']}' is not listed in frameworks")
        rules = doc.get("rules", {})
        self.purposes = {p["id"]: p for p in doc.get("purposes", [])}
        if len(self.purposes) != len(doc.get("purposes", [])):
            errs.append("purposes: duplicate id")
        ids = set()
        for n, o in enumerate(rules.get("overrides", [])):
            where = f"rules/overrides/{o.get('id', n)}"
            if "id" in o:
                if o["id"] in ids:
                    errs.append(f"{where}: duplicate id")
                ids.add(o["id"])
            if "purpose" in o and o["purpose"] not in self.purposes:
                errs.append(f"{where}: purpose '{o['purpose']}' is not declared in purposes")
            if "on_unmet" in o and "requires" not in o:
                errs.append(f"{where}: on_unmet needs requires")
        if errs:
            raise OppError("; ".join(errs))
        self.rules = {s: dict(DEFAULT_RULES[s], **rules.get("default", {}).get(s, {})) for s in SENSITIVITY}
        self.overrides = rules.get("overrides", [])

    def known(self, cid):
        return cid in self.catalog or cid in self.concepts

    def base_class(self, cid):
        """The catalog class behind a class or concept id."""
        return self.catalog.get(self.concepts[cid]["extends"]) if cid in self.concepts else self.catalog.get(cid)

    def profile(self, cid):
        """(sensitivity, handling) of a class or concept, after the model's classification settings."""
        base = self.base_class(cid)
        st = self.settings.get(base["id"], {})
        s, h = st.get("sensitivity", base["sensitivity"]), st.get("handling", base["handling"])
        c = self.concepts.get(cid, {})
        return stricter(c.get("sensitivity", s), s, SENSITIVITY), stricter(c.get("handling", h), h, HANDLING)

    def label(self, cid):
        return (self.concepts.get(cid) or self.catalog.get(cid))["label"]

    def decide(self, cid, destination, mode=None, purpose=None, sensitivity=None, handling=None, target_names=(),
               today=None):
        """The decision for content of class/concept `cid` going to `destination` (spec section 5).

        `destination` is a category. `mode` is how the destination will process the content: a mode of a
        destination registry entry, or None for an ordinary plaintext API. `purpose` is the purpose the caller
        is authorised for, or None. Returns {action, rule, obligations, unmet, reason}."""
        if destination not in DESTINATIONS:
            raise OppError(f"unknown destination {destination}")
        if purpose is not None and purpose not in self.purposes:
            raise OppError(f"unknown purpose {purpose}")
        mode = mode or PLAINTEXT_MODE
        s0, h0 = self.profile(cid)
        s, h = sensitivity or s0, handling or h0

        def result(action, rule, o=None, unmet=False):
            return {"action": h if action == "handling" else action, "rule": rule, "unmet": unmet,
                    "obligations": [] if unmet or o is None else list(o.get("obligations", [])),
                    "reason": "" if unmet else (o or {}).get("reason", "")}

        matches = [(n, o) for n, o in enumerate(self.overrides)
                   if o["destination"] == destination and o["target"] in (cid, *target_names)]
        conditional = lambda o: "requires" in o or "purpose" in o       # noqa: E731
        hard_block = next(((n, o) for n, o in matches if o["action"] == "block" and not conditional(o)), None)
        for n, o in matches:
            rule = o.get("id", f"overrides[{n}]")
            if conditional(o) and hard_block:               # a conditional override never lifts a plain block
                continue
            if "purpose" in o and o["purpose"] != purpose:
                continue                                    # a grant for another purpose does not apply
            if "requires" in o and not satisfies(mode, o["requires"], today):
                if o.get("on_unmet", "block") == "fall_through":
                    continue
                return result(o.get("on_unmet", "block"), rule, o, unmet=True)
            return result(o["action"], rule, o)
        return result(self.rules[s][destination], f"default.{s}.{destination}")

    def action(self, cid, destination, sensitivity=None, handling=None, target_names=(), mode=None, purpose=None,
               today=None):
        """Action for content of class/concept `cid` going to `destination` (spec section 5)."""
        return self.decide(cid, destination, mode, purpose, sensitivity, handling, target_names, today)["action"]

    def fields(self):
        """(source, dataset, field) for every field."""
        for s in self.doc["sources"]:
            for d in s["datasets"]:
                for f in d.get("fields", []):
                    yield s, d, f

    def field_profile(self, f):
        """(sensitivity, handling) of a field: its overrides, else the strictest of its classes."""
        sens, hand = "public", "allow"
        for c in f.get("classes", []):
            s, h = self.profile(c["class"])
            sens, hand = stricter(s, sens, SENSITIVITY), stricter(h, hand, HANDLING)
        return f.get("sensitivity", sens), f.get("handling", hand)


def effective_assurance(mode, today=None):
    """The assurance a mode can claim today: its evidence must be present, unexpired and of the right kind."""
    import datetime
    today = today or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    level = mode.get("assurance", "asserted")
    live = [e for e in mode.get("evidence", []) if e.get("expires", "9999-12-31") >= today]
    if level == "asserted" or not live:
        return "asserted"
    if level == "verified" and not any(e["kind"] in VERIFIABLE_EVIDENCE for e in live):
        return "approved"
    return level


def _meets(mode, req, today):
    if "mechanism" in req and mode.get("mechanism") != req["mechanism"]:
        return False
    if "key_custody" in req and mode.get("key_custody") != req["key_custody"]:
        return False
    for key, order in (("plaintext_access", PLAINTEXT_ACCESS), ("retention", RETENTION)):
        if key in req and order.index(mode.get(key, order[-1])) > order.index(req[key]):
            return False
    if "regions" in req and mode.get("region") not in req["regions"]:
        return False
    need = req.get("assurance", "approved")                 # a bare provider assertion never satisfies a rule
    return ASSURANCE.index(effective_assurance(mode, today)) >= ASSURANCE.index(need)


def satisfies(mode, requires, today=None):
    """True when `mode` meets `requires` (one Requirement, or `any_of` a list of them)."""
    return any(_meets(mode, r, today) for r in requires.get("any_of", [requires]))


class Destinations:
    """A destination registry: the actual services behind the destination categories (spec section 5.1)."""

    def __init__(self, doc):
        doc = read(doc)
        errs = schema_errors(doc, "destinations")
        seen = set()
        for d in ([] if errs else doc["destinations"]):
            if d["id"] in seen or d["id"] in DESTINATIONS:
                errs.append(f"destinations/{d['id']}: id is a duplicate or a category name")
            seen.add(d["id"])
            modes = [m["id"] for m in d["modes"]]
            if len(set(modes)) != len(modes):
                errs.append(f"destinations/{d['id']}: duplicate mode id")
            for m in d["modes"]:
                kinds = {e["kind"] for e in m.get("evidence", [])}
                if m["assurance"] != "asserted" and not kinds:
                    errs.append(f"destinations/{d['id']}/{m['id']}: assurance '{m['assurance']}' needs evidence")
                if m["assurance"] == "verified" and not kinds & set(VERIFIABLE_EVIDENCE):
                    errs.append(f"destinations/{d['id']}/{m['id']}: 'verified' needs attestation or client_build evidence")
                if m["mechanism"] == "plaintext" and m["plaintext_access"] != "provider":
                    errs.append(f"destinations/{d['id']}/{m['id']}: a plaintext mode gives the provider plaintext access")
        if errs:
            raise OppError("; ".join(errs))
        self.doc, self.name = doc, doc["name"]
        self.items = {d["id"]: d for d in doc["destinations"]}

    def __contains__(self, did):
        return did in self.items

    def resolve(self, destination, mode=None):
        """(category, entry or None, mode) for a destination id or a bare category.

        A bare category is an ordinary plaintext service. A registry entry with several modes needs `mode`."""
        if destination in DESTINATIONS:
            if mode not in (None, "plaintext"):
                raise OppError(f"mode '{mode}' needs a destination id, not the category '{destination}'")
            return destination, None, PLAINTEXT_MODE
        if destination not in self.items:
            raise OppError(f"unknown destination {destination}")
        entry = self.items[destination]
        modes = {m["id"]: m for m in entry["modes"]}
        if mode is None and len(modes) > 1:
            raise OppError(f"destination {destination} has several modes; name one of {sorted(modes)}")
        if mode is not None and mode not in modes:
            raise OppError(f"destination {destination} has no mode '{mode}'")
        return entry["category"], entry, modes[mode] if mode else entry["modes"][0]

    def for_endpoint(self, host):
        """The registry entry whose `endpoints` match a host name, or None. `*` matches any run of characters."""
        def rx(pat):
            return re.compile(".*".join(map(re.escape, pat.lower().split("*"))))
        for d in self.items.values():
            if any(rx(pat).fullmatch(host.lower()) for pat in d.get("endpoints", [])):
                return d
        return None


def strictest_action(actions):
    return max(actions, key=ACTION_ORDER.index) if actions else "allow"


@lru_cache(maxsize=None)
def presets():
    """The industry presets that ship with the standard: {id: preset}."""
    doc = read(_data_dir() / "presets" / "industries.preset.yaml")
    errs = _preset_errors(doc)
    if errs:
        raise OppError("; ".join(errs))
    return {p["id"]: p for p in doc["presets"]}


def _preset_errors(doc, catalog=None):
    errs = schema_errors(doc, "presets")
    cat = catalog or baseline()
    for p in doc.get("presets", []):
        errs += [f"presets/{p.get('id')}: unknown class {c}" for c in p.get("focus_classes", []) if c not in cat]
    return errs


def preset_for_naics(code):
    """The preset whose longest NAICS prefix matches a 2- to 6-digit code, or 'generic'."""
    code, best, length = str(code), "generic", 0
    for pid, p in presets().items():
        for pre in p["naics_prefixes"]:
            if code.startswith(pre) and len(pre) > length:
                best, length = pid, len(pre)
    return presets()[best]


def validate(src, catalog=None):
    """Problems in a catalog, model, presets or destination registry document; empty when it conforms."""
    doc = read(src)
    try:
        if kind_of(doc) == "presets":
            return _preset_errors(doc, catalog)
        if kind_of(doc) == "destinations":
            Destinations(doc)
        elif kind_of(doc) == "catalog":
            Catalog(doc)
        else:
            Model(doc, catalog)
    except OppError as e:
        return str(e).split("; ")
    return []
