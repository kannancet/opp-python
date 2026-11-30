import copy
from pathlib import Path

import pytest
import yaml

import opp

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "northwind-coaching.opp.yaml"


def ex():
    return yaml.safe_load(EX.read_text())


def test_baseline_catalog_conforms():
    c = opp.baseline()
    assert len(c.classes) >= 170
    groups = {cl["group"] for cl in c.classes.values()}
    assert groups == {"personal", "financial", "special", "credential", "confidential", "national_id"}
    # every GDPR Art. 9 class is restricted and blocked by default
    for cid, cl in c.classes.items():
        if cid.startswith("special."):
            assert cl["sensitivity"] == "restricted"


def test_example_model_conforms():
    assert opp.validate(EX) == []


def test_default_rules_and_overrides():
    m = opp.Model(EX)
    assert m.action("personal.email", "internal") == "allow"
    assert m.action("personal.email", "external_ai") == "pseudonymize"     # confidential -> handling
    assert m.action("personal.email", "public") == "block"
    assert m.action("credential.secret", "internal") == "redact"           # restricted -> handling
    assert m.action("special.health", "partner") == "block"
    assert m.action("org.coachee_notes", "internal") == "pseudonymize"     # override
    assert m.action("org.coachee_notes", "external_ai") == "block"         # concept tightened to restricted
    assert opp.strictest_action(["allow", "redact", "review"]) == "review"


def test_field_profile_takes_the_strictest_class():
    m = opp.Model(EX)
    f = {"name": "x", "classes": [{"class": "personal.email", "confidence": 1, "status": "proposed"},
                                  {"class": "credential.secret", "confidence": 1, "status": "proposed"}]}
    assert m.field_profile(f) == ("restricted", "redact")


@pytest.mark.parametrize("mutate, message", [
    (lambda d: d["concepts"].__setitem__(0, dict(d["concepts"][0], sensitivity="public")), "sensitivity lower"),
    (lambda d: d["concepts"].__setitem__(0, dict(d["concepts"][0], extends="personal.nope")), "unknown class"),
    (lambda d: d["sources"][0].__setitem__("locator", "postgresql://bob:hunter2@db/crm"), "credentials"),
    (lambda d: d["identifiers"][0].__setitem__("pattern", "CE-[0-9"), "invalid pattern"),
    (lambda d: d["sources"][0]["datasets"][0]["fields"][0].__setitem__("identifier", "nope"), "unknown identifier"),
    (lambda d: d.__setitem__("colour", "blue"), "Additional properties"),
])
def test_invalid_models_are_rejected(mutate, message):
    d = copy.deepcopy(ex())
    mutate(d)
    errs = opp.validate(d)
    assert errs and any(message in e for e in errs), errs


def test_evidence_cannot_carry_values_by_schema():
    d = ex()
    d["sources"][0]["datasets"][0]["fields"][1]["classes"][0]["evidence"][0]["value"] = "Jane Doe"
    assert opp.validate(d)


def test_industry_presets():
    p = opp.presets()
    assert len(p) == 15 and opp.validate(ROOT / "src" / "opp" / "_data" / "presets" / "industries.preset.yaml") == []
    assert opp.preset_for_naics("622110")["id"] == "healthcare"
    assert "special.health" in p["healthcare"]["focus_classes"]
    assert opp.preset_for_naics("999999")["id"] == "generic"


def test_classification_settings_make_a_class_stricter():
    d = opp.read(EX)
    d["classifications"] = [{"class": "confidential.revenue", "sensitivity": "restricted", "handling": "block",
                             "name_hints": ["net_sales"], "reason": "Inside information until results day.", "status": "certified"}]
    m = opp.Model(d)
    assert m.profile("confidential.revenue") == ("restricted", "block")
    assert m.action("confidential.revenue", "internal") == "block"          # restricted + internal -> handling
    plain = opp.read(EX)
    plain.pop("classifications", None)
    assert opp.Model(plain).action("confidential.revenue", "internal") == "allow"


def test_classification_settings_cannot_loosen_or_invent_classes():
    d = opp.read(EX)
    d["classifications"] = [{"class": "special.health", "sensitivity": "public", "reason": "x", "status": "proposed"},
                            {"class": "org.made_up", "reason": "x", "status": "proposed"}]
    errs = opp.validate(d)
    assert any("special.health: sensitivity lower" in e for e in errs)
    assert any("org.made_up: not a class" in e for e in errs)
