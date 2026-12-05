"""Open Privacy Protocol (OPP) for Python: load, validate and apply OPP documents, and call OPP Engine.

https://openprivacyprotocol.com/ · https://github.com/kannancet/opp-python
"""
from .core import (ACTION_ORDER, DEFAULT_RULES, DESTINATIONS, HANDLING, SENSITIVITY, SPEC_VERSION, Catalog,  # noqa: F401
                   ASSURANCE, MECHANISMS, OBLIGATIONS, PLAINTEXT_MODE, Destinations, effective_assurance, satisfies, version_errors,
                  Model, OppError, baseline, kind_of, preset_for_naics, presets, read, schema, schema_errors, strictest_action, validate)

__version__ = "0.2.0a3"  # package version; SPEC_VERSION is the specification it implements

__all__ = ["ACTION_ORDER", "DEFAULT_RULES", "DESTINATIONS", "HANDLING", "SENSITIVITY", "SPEC_VERSION", "Catalog", "Model",
           "ASSURANCE", "MECHANISMS", "OBLIGATIONS", "PLAINTEXT_MODE", "Destinations", "effective_assurance", "satisfies", "version_errors",
           "OppError", "baseline", "kind_of", "preset_for_naics", "presets", "read", "schema", "schema_errors", "strictest_action", "validate"]
