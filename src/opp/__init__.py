"""Open Privacy Protocol (OPP) for Python: load, validate and apply OPP documents, and call OPP Engine.

https://openprivacyprotocol.com/ · https://github.com/kannancet/opp-python
"""
from .core import (ACTION_ORDER, DEFAULT_RULES, DESTINATIONS, HANDLING, SENSITIVITY, SPEC_VERSION, Catalog,  # noqa: F401
                  Model, OppError, baseline, kind_of, preset_for_naics, presets, read, schema, schema_errors, strictest_action, validate)

__version__ = "0.1.0a1"  # package version; SPEC_VERSION is the specification it implements

__all__ = ["ACTION_ORDER", "DEFAULT_RULES", "DESTINATIONS", "HANDLING", "SENSITIVITY", "SPEC_VERSION", "Catalog", "Model",
           "OppError", "baseline", "kind_of", "preset_for_naics", "presets", "read", "schema", "schema_errors", "strictest_action", "validate"]
