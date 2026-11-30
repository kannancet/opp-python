"""opp validate FILE... | opp classes [--group G]"""
import argparse
import sys

from . import baseline, validate


def main(argv=None):
    ap = argparse.ArgumentParser(prog="opp", description="OPP standard tools")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check catalog and privacy-model documents")
    v.add_argument("files", nargs="+")
    c = sub.add_parser("classes", help="list the baseline catalog's classes")
    c.add_argument("--group", default=None)
    a = ap.parse_args(argv)
    if a.cmd == "validate":
        bad = 0
        for f in a.files:
            errs = validate(f)
            print(f"{f}: {'ok' if not errs else 'INVALID'}")
            for e in errs:
                print("  -", e)
            bad += bool(errs)
        return 1 if bad else 0
    for cid, cl in baseline().classes.items():
        if a.group in (None, cl["group"]):
            print(f"{cid:34} {cl['sensitivity']:13} {cl['handling']:13} {cl['label']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
