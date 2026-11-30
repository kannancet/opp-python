"""Copy the specification's schemas, baseline catalog, presets and example into this package.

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
for f in (spec / "examples").glob("*.opp.yaml"):
    shutil.copy(f, here / "examples" / f.name)
    print("synced", f.relative_to(spec))
