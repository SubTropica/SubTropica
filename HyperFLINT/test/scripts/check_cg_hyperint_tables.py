#!/usr/bin/env python3
"""Test U2 of the stage 9 plan: the stored reduction tables of HyperInt.

The file scripts/data/cg_reduction_hyperint_tables.txt of the SubTropica tree holds 62
entries of Maple's cgReduction (massless box, massless pentagon, two-loop kite; rules
Clique and Francis), one line per entry: tag|subset of integrated variables|polynomials.
For each of the six tables this script asks the engine for the table over the same
variables from the polynomials of the entry of the empty subset, and requires that every
stored entry exists with the same set of polynomials.  The stored polynomials are put in
the engine's normal form by the operation cg_canon.

Usage: check_cg_hyperint_tables.py <binary> <tables file> [--driver]
  <binary>  the hyperflint command-line binary (called as `<binary> eval-json`), or with
            --driver a program that reads one request from its standard input.
Exit 0 iff all 62 entries are reproduced.
"""
import argparse
import json
import re
import subprocess
import sys
from typing import Dict, List, Tuple


def call(binary: str, driver: bool, request: dict) -> dict:
    """Send one request and return the decoded response."""
    command = [binary] if driver else [binary, "eval-json"]
    done = subprocess.run(command, input=json.dumps(request).encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
    line = done.stdout.decode().strip().splitlines()[-1] if done.stdout.strip() else ""
    try:
        return json.loads(line)
    except ValueError:
        raise SystemExit("no JSON from the engine (exit %d): %r %r" % (done.returncode, line[:200], done.stderr[-300:]))


def split_set(text: str) -> List[str]:
    """The elements of a Maple set "{a, b, c}" (polynomials have no braces or commas)."""
    inner = text.strip()[1:-1].strip()
    return [part.strip() for part in inner.split(",")] if inner else []


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("binary")
    parser.add_argument("tables")
    parser.add_argument("--driver", action="store_true")
    args = parser.parse_args(argv)

    entries: Dict[str, List[Tuple[List[str], List[str]]]] = {}
    for line in open(args.tables, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        tag, subset, polys = line.split("|")
        entries.setdefault(tag, []).append((split_set(subset), split_set(polys)))
    total = sum(len(rows) for rows in entries.values())
    print("read %d entries in %d tables" % (total, len(entries)))

    matched = surplus = 0
    for tag, rows in sorted(entries.items()):
        rule = "Francis" if tag.endswith("Francis") else "Clique"
        inputs = next(polys for subset, polys in rows if subset == [])
        xvars = sorted({v for subset, _ in rows for v in subset}, key=lambda name: (re.sub(r"\d+", "", name), int(re.sub(r"\D", "", name) or 0)))
        names = sorted({name for _, polys in rows for poly in polys for name in re.findall(r"[A-Za-z][A-Za-z0-9]*", poly)})
        coeff = [name for name in names if name not in xvars]
        base = {"xvars": xvars, "coeff_vars": coeff, "rule": rule}
        table = call(args.binary, args.driver, dict(base, op="cg_table", id=tag, polys=inputs, entries="polys"))
        if table.get("error") or not table.get("complete"):
            print("FAIL %s: %s" % (tag, table.get("error", "the table is not complete")))
            continue
        mine = {tuple(sorted(entry["subset"])): sorted(entry["polys"]) for entry in table["entries"]}
        good = 0
        for subset, polys in rows:
            if polys:
                canon = call(args.binary, args.driver, dict(base, op="cg_canon", id=tag, polys=polys))
                if canon.get("error"):
                    print("FAIL %s %s: %s" % (tag, subset, canon["error"]))
                    continue
                stored = sorted(canon["polys"])
            else:
                stored = []
            got = mine.get(tuple(sorted(subset)))
            if got == stored:
                good += 1
            else:
                print("DIFF %s %s:\n   stored %s\n   engine %s" % (tag, subset, stored, got))
        extra = sorted(set(mine) - {tuple(sorted(subset)) for subset, _ in rows})
        print("%s %s: %d of %d stored entries reproduced; %d entries of the engine are not in the file%s"
              % ("PASS" if good == len(rows) and not extra else "FAIL", tag, good, len(rows), len(extra), (" " + str(extra)) if extra else ""))
        matched += good
        surplus += len(extra)   # an entry where HyperInt has none is the dangerous direction
    print("stored HyperInt entries reproduced: %d of %d" % (matched, total))
    return 0 if matched == total and total == 62 and surplus == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
