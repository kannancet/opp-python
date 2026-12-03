"""Copy the specification's schemas, baseline catalog, presets, examples and conformance fixtures into this package.

    python scripts/sync_spec.py ../open-privacy-protocol      # a checkout of the spec repository

Run it when the specification changes, then bump SPEC_VERSION in src/opp/core.py if its version changed."""
import shutil
import sys
from pathlib import Path

spec = Path(sys.argv[1] if len(sys.argv) > 1 else "../open-privacy-protocol").resolve()
here = Path(__file__).resolve().parents[1]
data = here / "src" / "opp" / "_data"
for sub, pattern in (("schema", "*.json"), ("catalog", "*.yaml"), ("presets", "*.yaml")):
    (data / sub).mkdir(parents=True, exist_ok=True)
    for f in (spec / sub).glob(pattern):
        shutil.copy(f, data / sub / f.name)
        print("synced", f.relative_to(spec))
for pattern in ("*.opp.yaml", "*.destinations.yaml"):
    for f in (spec / "examples").glob(pattern):
        shutil.copy(f, here / "examples" / f.name)
        print("synced", f.relative_to(spec))
# The conformance fixtures every implementation must pass (specification section 8).
shutil.copytree(spec / "conformance", here / "conformance", dirs_exist_ok=True)
shutil.copy(spec / "tests" / "test_conformance.py", here / "tests" / "test_conformance.py")
print("synced conformance/")
