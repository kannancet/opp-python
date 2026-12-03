"""Runs the shared conformance fixtures (conformance/) against this implementation."""
import json
import pathlib

import pytest

import opp

C = pathlib.Path(__file__).resolve().parents[1] / "conformance"
SUITE = json.loads((C / "cases.json").read_text())
MODEL = opp.Model(C / SUITE["model"])
REGISTRY = opp.Destinations(C / SUITE["destinations"])


def test_fixture_documents_conform():
    assert opp.validate(C / SUITE["model"]) == []
    assert opp.validate(C / SUITE["destinations"]) == []


@pytest.mark.parametrize("case", SUITE["cases"], ids=lambda c: c["name"])
def test_case(case):
    category, _, mode = REGISTRY.resolve(case["destination"], case.get("mode"))
    got = MODEL.decide(case["class"], category, mode=mode, purpose=case.get("purpose"), today=case["today"])
    assert {k: got[k] for k in case["expect"]} == case["expect"]


@pytest.mark.parametrize("path", sorted((C / "invalid").glob("*.yaml")), ids=lambda p: p.name)
def test_invalid_documents_are_rejected(path):
    assert opp.validate(path), f"{path.name} must be rejected"


def test_action_without_a_mode_fails_closed():
    # A caller that only knows the 0.1 call gets the plaintext answer, never the conditional grant.
    assert MODEL.action("special.health", "external_ai") == "block"
    assert MODEL.action("personal.email", "external_ai") == "pseudonymize"


def test_registry_lookup():
    assert REGISTRY.for_endpoint("eu.inference.vendor-x.example")["id"] == "vendor-x"
    assert REGISTRY.for_endpoint("bryvela.jp") is None
    assert REGISTRY.for_endpoint("api.vendor-x.example.evil.test") is None
    with pytest.raises(opp.OppError):
        REGISTRY.resolve("vendor-x")                # two modes: one must be named
    with pytest.raises(opp.OppError):
        REGISTRY.resolve("external_ai", "enclave")  # a category has no protected mode
    assert REGISTRY.resolve("external_ai")[2]["mechanism"] == "plaintext"


def test_0_1_documents_still_load_unchanged():
    ex = C.parent / "examples" / "northwind-coaching.opp.yaml"
    m = opp.Model(ex)
    assert m.doc["opp"].startswith("0.1") and m.action("org.coachee_notes", "internal") == "pseudonymize"
