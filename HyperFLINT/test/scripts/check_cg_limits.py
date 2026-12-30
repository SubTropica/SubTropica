#!/usr/bin/env python3
"""Limits and malformed requests of the operations cg_* (stage 9 of the v2 plan).

  1. sweep: paths, tables and searches of the fixture file under memory limits (fractions
     of what the full request holds, deterministic) and time limits.  A capped response
     never states a verdict: no score, count, best order or check, not complete, not
     exhausted; what it does state is the beginning of the full answer.
  2. a step on many polynomials without the pivot, which makes no FLINT call and up to
     10^6 edges: it stops at its time limit and at its memory limit.
  3. a batch in which one request overruns inside one factorization: the requests before it
     are answered, it gets a line with the error_kind "overrun", the process ends with exit
     code 98, and the batch without it is answered in full.
  4. malformed requests: each gives an error line, and the batch goes on.

Usage: check_cg_limits.py <binary> <reference.jsonl> [--driver]
Exit 0 iff everything holds.  About 20 s.
"""
import argparse
import json
import os
import random
import subprocess
import sys
import time
from typing import List, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare_cg_reference as reference  # noqa: E402

FAILED = 0


def check(label: str, ok: bool, detail: object = "") -> None:
    global FAILED
    print("%s  %s%s" % ("PASS" if ok else "FAIL", label, "" if ok else "   [%s]" % str(detail)[:400]))
    FAILED += 0 if ok else 1


def batch(command: List[str], requests: List[dict], **more: object) -> Tuple[List[dict], int, float]:
    """The lines of a cg_batch, its exit code and its seconds."""
    body = json.dumps(dict({"op": "cg_batch", "requests": requests}, **more))
    started = time.time()
    done = subprocess.run(command, input=body.encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    rows = [json.loads(line) for line in done.stdout.decode().splitlines() if line.startswith("{")]
    return rows, done.returncode, time.time() - started


def sweep(command: List[str], binary: str, driver: bool, path: str) -> None:
    random.seed(3)
    cases = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    picked = [case for case in cases if case["kind"] in ("path", "search", "table") and
              (case["id"].startswith(("ladder2", "ladder3-path", "ladder3-search", "dbox-gauge1", "banana")) or
               (case["kind"] == "table" and random.random() < 0.1))]
    full = reference.run_batch(binary, driver, [reference.request_of(case, [], 0) for case in picked], 0)
    requests, about = [], {}
    for case in picked:
        whole = full[case["id"]]
        for k in range(10):
            request = reference.request_of(case, [], 0)
            request["id"] = "%s#%d" % (case["id"], k)
            if k < 8:
                request["memory_mb"] = whole["stats"]["bytes"] / 2.0 ** 20 * random.random() * 1.05
            else:
                request["time_cap_s"] = max(whole["seconds"], 1e-4) * random.random() * 1.2
            requests.append(request)
            about[request["id"]] = (case, whole)
    capped = midway = 0
    bad = []
    for at in range(0, len(requests), 100):
        got = reference.run_batch(binary, driver, requests[at:at + 100], 0)
        for request in requests[at:at + 100]:
            case, whole = about[request["id"]]
            row, kind = got.get(request["id"]), case["kind"]
            if row is None or "error" in row:
                bad.append((request["id"], str(row)[:120]))
                continue
            if not row.get("capped"):
                if reference.compare(case, row):
                    bad.append((request["id"], reference.compare(case, row)))
                continue
            capped += 1
            if kind == "path":
                midway += len(row["rows"]) > 1
                graphs = [r["fp"] for r in whole["rows"]]
                if row["complete"] or "score" in row or [r["fp"] for r in row["rows"]] != graphs[:len(row["rows"])]:
                    bad.append((request["id"], "a capped path"))
            elif kind == "table":
                midway += row["levels_done"] > 0
                entries = {tuple(e["subset"]): e["fp"] for e in whole["entries"]}
                if row["complete"] or any(name in row for name in ("order_count", "best", "check_orders")) or \
                        any(entries.get(tuple(e["subset"])) != e["fp"] for e in row["entries"]):
                    bad.append((request["id"], "a capped table"))
            else:
                midway += row["steps"] > 0
                orders = [(o["order"], o["score"]) for o in whole["orders"]]
                if row["exhausted"] or [(o["order"], o["score"]) for o in row["orders"]] != orders[:len(row["orders"])]:
                    bad.append((request["id"], "a capped search"))
    check("sweep: %d requests, %d capped (%d of them midway), no capped response states a verdict" % (len(requests), capped, midway),
          not bad and capped > 100 and midway > 50, bad[:3])


#: 3.0 million terms after expansion: reading and factoring it takes seconds, without a
#: limit test in between.
SLOW = "(1+x+y+z+u)^90 + x*y"


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("binary")
    parser.add_argument("reference")
    parser.add_argument("--driver", action="store_true")
    args = parser.parse_args(argv)
    command = [args.binary] if args.driver else [args.binary, "eval-json"]

    sweep(command, args.binary, args.driver, args.reference)

    # 2. a step without FLINT calls
    many = ["%d*a + b + %d*z*0" % (k, k) for k in range(1, 1801)]
    step = {"op": "cg_step", "id": "edges", "xvars": ["z"], "coeff_vars": ["a", "b"], "polys": many, "pivot": "z"}
    rows, _, seconds = batch(command, [dict(step, time_cap_s=0.7)])
    check("a step on 1,800 polynomials without the pivot stops at a time limit of 0.7 s (%.1f s with the reading of the request)" % seconds,
          rows[0].get("capped") is True and rows[0].get("cap_cause") == "time" and seconds < 5, (rows[0].get("status"), seconds))
    rows, _, _ = batch(command, [dict(step, memory_mb=5)])
    check("and at a memory limit of 5 MB", rows[0].get("capped") is True and rows[0].get("cap_cause") == "memory", str(rows[0])[:200])

    # a graph without triangles: complete bipartite between even and odd positions, so that
    # both lists that the loop over the triangles intersects are long and share nothing
    halves = [[i, j] for i in range(0, 2400) for j in range(i + 1, 2400, 2)]
    bipartite = dict(step, id="bipartite", polys=["%d*a + b" % k for k in range(1, 2401)], compat=halves)
    rows, _, seconds = batch(command, [dict(bipartite, time_cap_s=0.7)], kill_margin_s=30)
    check("a step on 1.44 million edges without a triangle stops at a time limit of 0.7 s (%.1f s with the reading of the request)" % rows[0].get("seconds", -1),
          rows[0].get("capped") is True and rows[0].get("seconds", 99) < 1.5, (rows[0].get("status"), rows[0].get("seconds"), seconds))
    rows, code, _ = batch(command, [{"op": "cg_path", "id": "margin", "xvars": ["x"], "coeff_vars": [], "polys": ["1+x"], "order": ["x"], "time_cap_s": 5}], kill_margin_s=1e300)
    check("a huge margin of the watchdog does not end the batch", code == 0 and rows[0].get("complete") is True, (code, rows[:1]))

    # 3. an overrun inside one factorization
    small = {"op": "cg_path", "xvars": ["x", "y"], "coeff_vars": [], "polys": ["1+x+y"], "order": ["x", "y"], "time_cap_s": 30}
    slow = {"op": "cg_path", "id": "slow", "xvars": ["x", "y"], "coeff_vars": ["z", "u"], "polys": [SLOW],
            "order": ["x", "y"], "time_cap_s": 0.05}
    rows, _, seconds = batch(command, [dict(slow, time_cap_s=60)])
    alone = seconds
    rows, code, seconds = batch(command, [dict(small, id="before"), slow, dict(small, id="after")], total_cap_s=100, kill_margin_s=0.1)
    ids = {row.get("id"): row for row in rows}
    check("a request that overruns inside one computation (%.1f s alone) ends the batch %.1f s after the start with exit code 98" % (alone, seconds),
          alone > 1.0 and code == 98 and seconds < alone, (alone, code, seconds))
    check("the request before it is answered, it has a line with the kind \"overrun\", the request after it has none",
          ids.get("before", {}).get("complete") is True and ids.get("slow", {}).get("error_kind") == "overrun" and "after" not in ids and
          not any("done" in row for row in rows), list(ids))
    rows, code, _ = batch(command, [dict(small, id="before"), dict(small, id="after")], total_cap_s=100, kill_margin_s=0.1)
    check("the batch without it is answered in full", code == 0 and [row.get("complete") for row in rows[:2]] == [True, True] and rows[-1].get("done") == 2, code)

    # 4. malformed requests in one batch
    good = dict(small, id="good")
    broken = [
        ("a division by zero", dict(small, polys=["x + y/0"]), "parse"),
        ("a division by an expression", dict(small, polys=["x + y/(1-1)"]), "parse"),
        ("a division by a power", dict(small, polys=["x + 1/2^3"]), "parse"),
        ("a symbol in neither list", dict(small, polys=["x + y + s"]), "parse"),
        ("no polynomials", dict(small, polys=[]), "input"),
        ("a polynomial that is a number type", dict(small, polys=[1]), "failed"),
        ("an order that is too short", dict(small, order=["x"]), "input"),
        ("an order that repeats a variable", dict(small, order=["x", "x"]), "input"),
        ("a zero polynomial", dict(small, polys=["x - x"]), "input"),
        ("a variable named twice", dict(small, xvars=["x", "x"], order=["x", "x"]), "input"),
        ("an unknown rule", dict(small, rule="Brown"), "input"),
        ("max_orders that is not a count", {"op": "cg_search", "xvars": ["x"], "coeff_vars": [], "polys": ["1+x"], "max_orders": 1.5}, "input"),
        ("a negative max_orders", {"op": "cg_search", "xvars": ["x"], "coeff_vars": [], "polys": ["1+x"], "max_orders": -1}, "input"),
        ("a time limit that is a string", dict(small, time_cap_s="soon"), "failed"),
        ("a negative time limit", dict(small, time_cap_s=-1), "input"),
        ("a negative memory limit", dict(small, memory_mb=-1), "input"),
        ("a number of best orders beyond the bound", {"op": "cg_table", "xvars": ["x"], "coeff_vars": [], "polys": ["1+x"], "best": 1e300}, "input"),
        ("a variable name that is an expression", dict(small, coeff_vars=["x-1"]), "input"),
        ("an error text cut inside a longer character", dict(small, polys=["x+" + "a" * 195 + "\u00e9\u00e9\u00e9\u00e9"]), "parse"),
    ]
    rows, code, _ = batch(command, [dict(request, id="broken%d" % k) for k, (_, request, _) in enumerate(broken)] + [good])
    ids = {row.get("id"): row for row in rows}
    for k, (label, _, kind) in enumerate(broken):
        row = ids.get("broken%d" % k, {})
        check("%s gives an error line (%s)" % (label, kind), row.get("error_kind") == kind and "complete" not in row, str(row)[:200])
    check("and the batch goes on after all of them", code == 0 and ids.get("good", {}).get("complete") is True and rows[-1].get("done") == len(broken) + 1, code)
    huge = dict(small, id="huge", time_cap_s=1e12, memory_mb=1e30)
    rows, _, _ = batch(command, [huge])
    check("limits beyond any use are no limits", rows[0].get("complete") is True, str(rows[0])[:200])
    rows, _, _ = batch(command, [dict(small, id="tiny", memory_mb=1e-9)])
    check("a memory limit below one byte is a limit, not none", rows[0].get("capped") is True, str(rows[0])[:200])

    # 5. the text of a request: a number in Mathematica's input form, and "op" behind the requests
    body = json.dumps(dict(small, id="input-form", time_cap_s=30)).replace('"time_cap_s": 30', '"time_cap_s": 1.*^-6')
    done = subprocess.run(command, input=body.encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    row = json.loads([text for text in done.stdout.decode().splitlines() if text.startswith("{")][-1])
    check("the number 1.*^-6 is refused, not read as 1", "error" in row and "complete" not in row, str(row)[:200])
    if not args.driver:
        body = '{"requests": [%s], "op": "cg_batch"}' % json.dumps(dict(small, id="nested"))
        done = subprocess.run(command, input=body.encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        rows = [json.loads(text) for text in done.stdout.decode().splitlines() if text.startswith("{")]
        check("a batch whose requests come before its operation is still a batch", len(rows) == 2 and rows[0].get("complete") is True and rows[1].get("done") == 1, rows)

    # 6. a caller that stops reading: the watchdog ends the process although a write blocks
    table = {"op": "cg_table", "xvars": ["x", "y", "z", "u"], "coeff_vars": ["s"], "polys": ["1+x+y+z+u", "x*y+s*z*u"], "entries": "polys", "time_cap_s": 2}
    child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    child.stdin.write(json.dumps({"op": "cg_batch", "requests": [dict(table, id="t%d" % k) for k in range(600)], "total_cap_s": 2, "kill_margin_s": 0.5}).encode())
    child.stdin.close()
    try:
        code = child.wait(timeout=10)
    except subprocess.TimeoutExpired:
        child.kill()
        code = "still running after 10 s"
    child.stdout.close()
    check("a batch whose reader does not read ends itself", code == 98, code)

    print("failed checks: %d" % FAILED)
    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
