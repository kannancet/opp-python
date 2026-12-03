<p align="center">
  <a href="https://openprivacyprotocol.com/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/kannancet/opp-python/main/assets/brand/logo-transparent-white.png">
      <img src="https://raw.githubusercontent.com/kannancet/opp-python/main/assets/brand/logo-transparent-dark.png" alt="Open Privacy Protocol" width="440">
    </picture>
  </a>
</p>

<h3 align="center">OPP for Python</h3>

<p align="center"><b>The privacy context layer for AI</b></p>

<p align="center">
  <a href="https://pypi.org/project/open-privacy-protocol/"><img alt="PyPI" src="https://img.shields.io/pypi/v/open-privacy-protocol?color=8964F4&style=flat-square"></a>
  <a href="LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-5689F5?style=flat-square"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-0B1025?style=flat-square&logo=python&logoColor=white">
  <img alt="Typed" src="https://img.shields.io/badge/typing-typed-4C5FD7?style=flat-square">
</p>

<!-- opp-nav:start -->
<p align="center">
  <a href="https://openprivacyprotocol.com/">openprivacyprotocol.com</a> &nbsp;·&nbsp; <a href="https://openprivacyprotocol.com/guide/"><b>Step-by-step guide</b></a> &nbsp;|&nbsp; <a href="https://github.com/kannancet/open-privacy-protocol">Spec</a> &nbsp;·&nbsp; <a href="https://github.com/kannancet/open-privacy-protocol-engine">Engine</a> &nbsp;·&nbsp; <a href="https://github.com/kannancet/open-privacy-protocol-model">Model</a> &nbsp;·&nbsp; <b>Python</b> &nbsp;·&nbsp; <a href="https://github.com/kannancet/opp-js">JavaScript</a>
</p>
<!-- opp-nav:end -->

---

The Python SDK for the [Open Privacy Protocol](https://openprivacyprotocol.com/) (OPP), the privacy context layer for AI: an open standard for what is private,
where it may go, how it must be protected there and for which purpose. Use
it to validate privacy models and destination registries, decide what an agent may share with each
destination (allow, generalize, pseudonymize, redact, block, or allow only on confidential or encrypted
compute), and call an
[OPP Engine](https://github.com/kannancet/open-privacy-protocol-engine) query server.

```bash
pip install open-privacy-protocol
```

## Start here

This library validates privacy models and calls OPP Engine. To set up the engine and a privacy model for your own data first, follow the **[step-by-step guide](https://openprivacyprotocol.com/guide/)**; each step ends with a check that it worked.

| Step | |
|---|---|
| 1 | [Install](https://openprivacyprotocol.com/guide/install/) |
| 2 | [Connect your data](https://openprivacyprotocol.com/guide/connect/) |
| 3 | [Generate the privacy model](https://openprivacyprotocol.com/guide/generate/) |
| 4 | [Review and customize](https://openprivacyprotocol.com/guide/customize/) |
| 5 | [Test decisions](https://openprivacyprotocol.com/guide/test/) |
| 6 | [Serve to agents over MCP](https://openprivacyprotocol.com/guide/mcp/) |
| 7 | [Deploy as a service](https://openprivacyprotocol.com/guide/deploy/) |

New to the ideas? Read [Core concepts](https://openprivacyprotocol.com/get-started/concepts/). Want a five-minute try on example data first? See [Get started](https://openprivacyprotocol.com/get-started/).

## Quick start

```python
import opp

model = opp.Model("acme.opp.yaml")                  # validates against the bundled schemas and catalog
model.action("personal.email", "external_ai")      # 'pseudonymize'
model.action("special.health", "external_ai")      # 'block'
opp.strictest_action(["allow", "redact", "review"]) # 'review'
opp.preset_for_naics("622110")["id"]               # 'healthcare'
opp.validate("acme.opp.yaml")                      # [] when the document conforms
```

```bash
opp validate acme.opp.yaml       # validate any OPP document
opp classes --group special      # browse the baseline catalog
```

### Ask OPP Engine before an agent shares

```python
from opp.client import EngineClient

engine = EngineClient("http://127.0.0.1:8765", token="change-me")
result = engine.check("Email jane.doe@example.com about CE-204817", destination="external_ai")

if result["verdict"] in ("block", "review"):
    raise PermissionError(result["summary"])
send_to_llm(result["safe_content"] or original)   # pseudonymized when needed
```

Run the engine next to your agent with `opp-engine serve acme.opp.yaml --http 127.0.0.1:8765`.

### Protection-aware rules (OPP 0.2)

A rule can depend on how the destination processes content. The registry says what each service offers and
how far the claim is backed; the model says what that is good enough for.

```python
import opp

model = opp.Model("acme.opp.yaml")
registry = opp.Destinations("acme.destinations.yaml")

category, entry, mode = registry.resolve("hosted-llm", "confidential")
d = model.decide("special.health", category, mode=mode, purpose="medical_analysis")
d["action"]        # "allow" only if the mode meets the rule's requirement today, else "block"
d["obligations"]   # e.g. ["enforce_mode", "no_plaintext_fallback", "check_output", "record_decision"]
d["rule"]          # the override id, or the matrix cell that decided
```

`model.action(...)` still returns only the action. Called without a mode it answers for an ordinary
plaintext service, so a conditional rule never turns into a plain `allow`.

## What is included

| | |
|---|---|
| `opp.Model`, `opp.Catalog` | Load a privacy model or catalog, validate it, resolve every class and concept |
| `Model.action(class, destination)` | The action for content of a class going to `internal`, `partner`, `external_ai` or `public` |
| `opp.validate`, `opp.schema_errors` | Conformance checks, with every problem listed |
| `opp.baseline()`, `opp.presets()`, `opp.preset_for_naics()` | The baseline catalog (179 classes) and 15 industry presets, bundled |
| `opp.client.EngineClient` | `check`, `explain`, `classes`, `model`, `health` against OPP Engine, no extra dependencies |
| `opp` CLI | `opp validate`, `opp classes` |

The bundled schemas, catalog and presets come from the
[specification repository](https://github.com/kannancet/open-privacy-protocol); `opp.SPEC_VERSION` names the version.

<!-- opp-project:start -->
## The Open Privacy Protocol project

| Part | Repository | What it is |
|---|---|---|
| **OPP Spec** | [`open-privacy-protocol`](https://github.com/kannancet/open-privacy-protocol) | Specification, JSON Schemas, baseline catalog, industry presets |
| **OPP Engine** | [`open-privacy-protocol-engine`](https://github.com/kannancet/open-privacy-protocol-engine) | Generates privacy models from your sources and serves them over MCP and HTTP |
| **OPP Model** | [`open-privacy-protocol-model`](https://github.com/kannancet/open-privacy-protocol-model) | Open-weight detector for private values and confidential topics |
| **OPP for Python** | [`opp-python`](https://github.com/kannancet/opp-python) **(this repository)** | `pip install open-privacy-protocol` |
| **OPP for JavaScript** | [`opp-js`](https://github.com/kannancet/opp-js) | `npm install open-privacy-protocol` |

Website and documentation: **[openprivacyprotocol.com](https://openprivacyprotocol.com/)**
<!-- opp-project:end -->

## Development

```bash
pip install -e ".[test]" && pytest
python scripts/sync_spec.py ../open-privacy-protocol   # refresh the bundled spec files
```

Releases are published to PyPI from a `v*` tag by [`.github/workflows/release.yml`](.github/workflows/release.yml).

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
