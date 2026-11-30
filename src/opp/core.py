"""Load, validate and apply OPP documents (spec/spec.md)."""
import json
import re
from functools import lru_cache
from pathlib import Path

import yaml

SPEC_VERSION = "0.1.0.dev0"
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
    """The JSON Schema for 'catalog' or 'model'."""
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
    if "presets" in doc:
        return "presets"
    if "classes" in doc:
        return "catalog"
    if "catalog" in doc:
        return "model"
    raise OppError("not a OPP document: no 'classes' (catalog) or 'catalog' (model) at the root")


def schema_errors(doc, kind=None):
    import jsonschema
    v = jsonschema.Draft202012Validator(schema(kind or kind_of(doc)))
    return [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}"
            for e in sorted(v.iter_errors(doc), key=lambda e: list(map(str, e.absolute_path)))]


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
        if errs:
            raise OppError("; ".join(errs))
        rules = doc.get("rules", {})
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

    def action(self, cid, destination, sensitivity=None, handling=None, target_names=()):
        """Action for content of class/concept `cid` going to `destination` (spec section 5)."""
        if destination not in DESTINATIONS:
            raise OppError(f"unknown destination {destination}")
        s0, h0 = self.profile(cid)
        s, h = sensitivity or s0, handling or h0
        for o in self.overrides:
            if o["destination"] == destination and o["target"] in (cid, *target_names):
                a = o["action"]
                return h if a == "handling" else a
        a = self.rules[s][destination]
        return h if a == "handling" else a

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
    """Problems in a catalog, model or presets document; empty when it conforms."""
    doc = read(src)
    try:
        if kind_of(doc) == "presets":
            return _preset_errors(doc, catalog)
        if kind_of(doc) == "catalog":
            Catalog(doc)
        else:
            Model(doc, catalog)
    except OppError as e:
        return str(e).split("; ")
    return []
