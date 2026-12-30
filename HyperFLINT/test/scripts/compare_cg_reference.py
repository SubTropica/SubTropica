#!/usr/bin/env python3
"""Compare the compatibility-graph reduction of HyperFLINT with a reference file.

The reference file (scripts/cg_reference.wl of the SubTropica tree) holds one JSON object
per line: the inputs of a case and the values of the Mathematica module.  This script
sends every case to the engine in batches (operation cg_batch) and compares the fields
that the stage 9 plan lists under "What is compared":

  step    status, and the fingerprint of the new graph
  path    complete or not, the step and the variable at which it stops, the score, and
          the fingerprint after every step (step 0, the graph of the inputs, included)
  table   the subsets that have an entry, the fingerprint of every entry, the count of
          orders, the best orders with their scores, the checks of orders
  search  the orders in discovery order, and whether the search was exhausted

Counters of the search (steps, dead ends, states) are reported and not compared.

Usage:
  compare_cg_reference.py <binary> <reference.jsonl> [--driver] [--skip-clauses NAME ...]
      [--expect-difference] [--only KIND] [--batch N] [--time-cap SECONDS]

  --driver             <binary> reads a request from its standard input (default: it is
                       the hyperflint binary, called as `<binary> eval-json`)
  --skip-clauses       leave out edge clauses in the engine (needs HF_CG_TEST_HOOKS=1,
                       which this script sets): a planted error
  --expect-difference  for planted errors: exit 0 iff at least one case differs in a
                       compared field, every case was answered without an error line or a
                       cap, and every response states the clauses that were left out

Exit 0 iff every case agrees (or, with --expect-difference, as described there).
"""
import argparse
import json
import os
import subprocess
import sys
import time
from typing import Dict, List, Optional, Tuple


#: Marks a case that the engine did not answer: a failure of the comparison, and never the
#: difference that a planted error is expected to make.
UNANSWERED = "unanswered: "


def run_batch(binary: str, driver: bool, requests: List[dict], total_cap: float) -> Dict[str, dict]:
    """Send the requests as one cg_batch and return the responses by id."""
    body = json.dumps({"op": "cg_batch", "requests": requests, "total_cap_s": total_cap, "kill_margin_s": 5})
    command = [binary] if driver else [binary, "eval-json"]
    env = dict(os.environ, HF_CG_TEST_HOOKS="1")
    done = subprocess.run(command, input=body.encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    out: Dict[str, dict] = {}
    finished = False
    for line in done.stdout.decode().splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if "done" in row:
            finished = True
            continue
        if row.get("id") in out:
            raise SystemExit("the engine answered the id %r twice" % row.get("id"))
        out[row.get("id")] = row
    if not finished:
        print("   (a batch ended without its last line; exit code %d)" % done.returncode)
    return out


def request_of(case: dict, skip: List[str], time_cap: float) -> dict:
    """The engine request of a reference case."""
    req = {key: case[key] for key in ("id", "xvars", "coeff_vars", "polys", "rule", "point_names", "point_a1", "point_a2", "point_r")}
    if skip:
        req["skip_clauses"] = skip
    if time_cap > 0:
        req["time_cap_s"] = time_cap
    kind = case["kind"]
    if kind == "step":
        req.update(op="cg_step", pivot=case["pivot"], compat=case["compat"])
    elif kind == "path":
        req.update(op="cg_path", order=case["order"], fingerprints=True)
    elif kind == "table":
        req.update(op="cg_table", vars=case["vars"], order_count=True, best=case["best"], check_orders=case["check_orders"], entries="fingerprints")
    elif kind == "search":
        req.update(op="cg_search", vars=case["vars"], max_orders=case["max_orders"])
    else:
        raise SystemExit("unknown kind %r" % kind)
    return req


def compare(case: dict, got: Optional[dict]) -> List[str]:
    """The differences between a reference case and the engine's response (empty: none)."""
    if got is None:
        return [UNANSWERED + "no response"]
    if got.get("error"):
        return [UNANSWERED + "error: %s (%s)" % (got["error"], got.get("error_kind"))]
    if got.get("capped"):
        return [UNANSWERED + "capped (%s)" % got.get("cap_cause")]
    want = case["expect"]
    diffs: List[str] = []
    kind = case["kind"]
    if got.get("n_polys") != len(case["polys"]) or got.get("n_xvars") != len(case["xvars"]):
        diffs.append("the engine read %s polynomials and %s variables" % (got.get("n_polys"), got.get("n_xvars")))
    if kind == "step":
        if got.get("status") != want["status"]:
            diffs.append("status %s, reference %s" % (got.get("status"), want["status"]))
        elif want["status"] == "ok" and got.get("fp") != want["fp"]:
            diffs.append("graph %s, reference %s" % (got.get("fp")[:2], want["fp"][:2]))
    elif kind == "path":
        if bool(got.get("complete")) != bool(want["complete"]):
            diffs.append("complete %s, reference %s" % (got.get("complete"), want["complete"]))
        else:
            fps = [row.get("fp") for row in got.get("rows", [])]
            if fps != want["fps"]:
                first = next((k for k, (a, b) in enumerate(zip(fps, want["fps"])) if a != b), min(len(fps), len(want["fps"])))
                diffs.append("the graphs differ from step %d on (%d rows, reference %d)" % (first, len(fps), len(want["fps"])))
            linear = [row.get("linear_next") for row in got.get("rows", [])]
            if linear != [True] * (len(linear) - 1) + [None if want["complete"] else False]:
                diffs.append("linear_next %s" % linear)
            if want["complete"]:
                if got.get("score") != want["score"]:
                    diffs.append("score %s, reference %s" % (got.get("score"), want["score"]))
                if len(got.get("rows", [])) != len(case["order"]) + 1:
                    diffs.append("a complete path with %d rows for %d variables" % (len(got.get("rows", [])), len(case["order"])))
            else:
                if got.get("status") != "nonlinear":
                    diffs.append("status %s, reference nonlinear" % got.get("status"))
                for name in ("n_nonlinear", "n_polys_at_stop"):   # the numbers of the reason string; absent in older files
                    if name in want and got.get(name) != want[name]:
                        diffs.append("%s %s, reference %s" % (name, got.get(name), want[name]))
                if got.get("stop_step") != want["stop_step"] or got.get("stop_var") != want["stop_var"]:
                    diffs.append("stops at step %s (%s), reference %s (%s)" % (got.get("stop_step"), got.get("stop_var"), want["stop_step"], want["stop_var"]))
    elif kind == "table":
        if bool(got.get("complete")) != bool(want["complete"]):
            diffs.append("complete %s, reference %s" % (got.get("complete"), want["complete"]))
        mine = {tuple(sorted(e["subset"])): e["fp"] for e in got.get("entries", [])}
        ref = {tuple(sorted(e["subset"])): e["fp"] for e in want["entries"]}
        if set(mine) != set(ref):
            diffs.append("entries for %d subsets, reference %d (only here %s, only there %s)"
                         % (len(mine), len(ref), sorted(set(mine) - set(ref))[:3], sorted(set(ref) - set(mine))[:3]))
        bad = [sub for sub in sorted(set(mine) & set(ref)) if mine[sub] != ref[sub]]
        if bad:
            diffs.append("%d of %d entries have another graph (first: %s)" % (len(bad), len(ref), list(bad[0])))
        if got.get("order_count") != want["order_count"]:
            diffs.append("order count %s, reference %s" % (got.get("order_count"), want["order_count"]))
        best = [(b["score"], b["order"]) for b in got.get("best", [])]
        if best != [(b["score"], b["order"]) for b in want["best"]]:
            diffs.append("best orders differ (%d here, %d there)" % (len(best), len(want["best"])))
        checks = [(c["ok"], c.get("fail_step")) for c in got.get("check_orders", [])]
        if checks != [(c["ok"], c.get("fail_step")) for c in want["checks"]]:
            diffs.append("checks of orders differ")
    elif kind == "search":
        orders = [o["order"] for o in got.get("orders", [])]
        if orders != want["orders"]:
            diffs.append("orders differ (%d here, %d there; first here %s, there %s)"
                         % (len(orders), len(want["orders"]), orders[:1], want["orders"][:1]))
        if bool(got.get("exhausted")) != bool(want["exhausted"]):
            diffs.append("exhausted %s, reference %s" % (got.get("exhausted"), want["exhausted"]))
    return diffs


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("binary")
    parser.add_argument("reference")
    parser.add_argument("--driver", action="store_true")
    parser.add_argument("--skip-clauses", nargs="*", default=[])
    parser.add_argument("--expect-difference", action="store_true")
    parser.add_argument("--only", default="")
    parser.add_argument("--batch", type=int, default=50)
    parser.add_argument("--time-cap", type=float, default=0.0)
    args = parser.parse_args(argv)

    cases = [json.loads(line) for line in open(args.reference, encoding="utf-8") if line.strip()]
    if args.only:
        cases = [case for case in cases if case["kind"] == args.only]
    ids = [case["id"] for case in cases]
    if len(set(ids)) != len(ids):
        raise SystemExit("the reference file has repeated ids")
    started = time.time()
    counts: Dict[str, List[int]] = {}
    differing: List[Tuple[str, List[str]]] = []
    counters = []
    for at in range(0, len(cases), args.batch):
        chunk = cases[at:at + args.batch]
        got = run_batch(args.binary, args.driver, [request_of(case, args.skip_clauses, args.time_cap) for case in chunk], 0)
        unknown = set(got) - {case["id"] for case in chunk}
        if unknown:
            raise SystemExit("the engine answered ids that were not sent: %s" % sorted(unknown)[:3])
        for case in chunk:
            response = got.get(case["id"])
            if response is not None and not response.get("error") and response.get("skip_clauses") != args.skip_clauses:
                differing.append((case["id"], [UNANSWERED + "the engine ran without the clauses %s, not %s" % (response.get("skip_clauses"), args.skip_clauses)]))
                counts.setdefault(case["kind"], [0, 0])[0] += 1
                counts[case["kind"]][1] += 1
                continue
            diffs = compare(case, response)
            tally = counts.setdefault(case["kind"], [0, 0])
            tally[0] += 1
            if diffs:
                tally[1] += 1
                differing.append((case["id"], diffs))
            if case["kind"] == "search" and response and not diffs:
                want = case["expect"]
                counters.append((response.get("steps") == want.get("steps"), response.get("dead_ends") == want.get("dead_ends"),
                                 response.get("states_visited") == want.get("states_visited")))
    for kind in sorted(counts):
        print("%-7s %5d cases, %d differ" % (kind, counts[kind][0], counts[kind][1]))
    for name, diffs in differing[:12]:
        print("DIFF %s: %s" % (name, "; ".join(diffs)))
    if len(differing) > 12:
        print("... and %d more" % (len(differing) - 12))
    if counters:
        print("search counters equal to the reference (not a criterion): steps %d, dead ends %d, states %d of %d"
              % (sum(c[0] for c in counters), sum(c[1] for c in counters), sum(c[2] for c in counters), len(counters)))
    total = sum(v[0] for v in counts.values())
    print("%d cases, %d differ, %.1f s%s" % (total, len(differing), time.time() - started,
                                             ("; clauses left out: %s" % args.skip_clauses) if args.skip_clauses else ""))
    if args.expect_difference:
        unanswered = [name for name, diffs in differing if any(diff.startswith(UNANSWERED) for diff in diffs)]
        if unanswered:
            print("%d cases were not answered as asked (first: %s), so the planted error was not tested" % (len(unanswered), unanswered[0]))
            return 1
        return 0 if differing else 1
    return 0 if not differing and total > 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
