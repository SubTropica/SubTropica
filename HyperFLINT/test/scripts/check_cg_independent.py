#!/usr/bin/env python3
"""An independent check of the compatibility-graph reduction (test I1 of the stage 9 plan).

The reduction step is written here from its definition, Definition 3.6.12 of E. Panzer's
thesis (arXiv:1506.07243) with the brackets of its equation (3.6.20), and not from the
clauses of the Mathematica module or of the engine:

  for f = f_up x + f_lo linear in the pivot x,
    [f, 0] = f_lo,   [f, oo] = f_up (f_lo if f_up = 0),   [f, g] = f_up g_lo - f_lo g_up,
    [0, oo] = 1;
  the new vertices are the irreducible factors of [f, 0], [f, oo] for every vertex f and of
  [f, g] for every compatible pair;
  two new vertices are compatible if both are factors of [a, b] [b, c] [a, c] for three
  mutually compatible elements a, b, c of {0, oo} and the vertices (0 and oo are
  compatible with everything).

Factorization is sympy's.  The script reads a reference file (scripts/cg_reference.wl of
the SubTropica tree, or the corpus reference), recomputes

  step records   one step on the given graph (rule Clique)
  path records   the single path from the complete graph on the factors of the inputs

and compares complete or not, the step at which a path stops, the score and the
fingerprint of every graph with the values in the file, which the engine reproduces
(compare_cg_reference.py).  The fingerprint is the one of that file: for P = 2^61 - 1 and
the points of the record, v = (p(a1), p(a2)) mod P or its negative, whichever is smaller,
c(p) = v1 + r0 v2, and a graph is (number of vertices, number of edges,
prod (r1 + c(p)), prod (r2 + c(p) + c(q) + r3 c(p) c(q))).

Usage: check_cg_independent.py <reference.jsonl> [--max-vars N] [--max-terms N]
           [--limit N] [--kinds step path] [--seconds S]
Needs sympy.  Exit 0 iff every case that was checked agrees and at least one was checked.
"""
import argparse
import itertools
import json
import signal
import sys
import time
from typing import Dict, FrozenSet, List, Optional, Tuple

try:
    import sympy as sp
except ImportError:                      # ctest reports the test as skipped
    print("sympy is not installed: the independent check was not run")
    sys.exit(77)

P = (1 << 61) - 1
ZERO, INF = "0", "oo"


class TooSlow(Exception):
    pass


def _alarm(signum, frame):
    raise TooSlow()


def normal(p: sp.Expr) -> sp.Expr:
    """Primitive part with a sign fixed by sympy's term order (the fingerprint ignores it)."""
    poly = sp.Poly(sp.expand(p), *sorted(p.free_symbols, key=str))
    _, prim = poly.primitive()
    if prim.LC() < 0:
        prim = -prim
    return prim.as_expr()


_FACS: Dict[sp.Expr, FrozenSet[sp.Expr]] = {}


def facs(p: sp.Expr) -> FrozenSet[sp.Expr]:
    """Irreducible factors without numbers and without single symbols."""
    p = sp.expand(p)
    if p in _FACS:
        return _FACS[p]
    out = set()
    if p != 0 and not p.is_number:
        for factor, _ in sp.factor_list(p)[1]:
            if not factor.is_number and not factor.is_Symbol:
                out.add(normal(factor))
    _FACS[p] = frozenset(out)
    return _FACS[p]


def parts(f: sp.Expr, x: sp.Symbol) -> Tuple[sp.Expr, sp.Expr]:
    """(f_up, f_lo) of f = f_up x + f_lo."""
    return sp.expand(sp.diff(f, x)), sp.expand(f.subs(x, 0))


def bracket(f, g, x: sp.Symbol) -> sp.Expr:
    """The brackets of (3.6.20); f, g are polynomials or the marks "0", "oo"."""
    if isinstance(f, str) and isinstance(g, str):
        return sp.Integer(1)
    if isinstance(f, str):
        f, g = g, f
    if isinstance(g, str):
        up, lo = parts(f, x)
        return lo if g == ZERO else (up if up != 0 else lo)
    a, b = parts(f, x)
    c, d = parts(g, x)
    return sp.expand(a * d - b * c)


def step(vertices: FrozenSet[sp.Expr], edges: FrozenSet[FrozenSet[sp.Expr]], x: sp.Symbol):
    """One reduction step by the definition.  None if a vertex is not linear in x."""
    if any(sp.degree(f, x) > 1 for f in vertices):
        return None

    def compatible(a, b) -> bool:
        return isinstance(a, str) or isinstance(b, str) or frozenset((a, b)) in edges

    def fac(a, b) -> FrozenSet[sp.Expr]:
        return facs(bracket(a, b, x))

    new_vertices = set()
    for f in vertices:
        new_vertices |= fac(f, ZERO) | fac(f, INF)
    for edge in edges:
        a, b = tuple(edge)
        new_vertices |= fac(a, b)
    new_edges = set()
    for a, b, c in itertools.combinations([ZERO, INF] + sorted(vertices, key=str), 3):
        if compatible(a, b) and compatible(b, c) and compatible(a, c):
            union = fac(a, b) | fac(b, c) | fac(a, c)
            for u, v in itertools.combinations(sorted(union, key=str), 2):
                new_edges.add(frozenset((u, v)))
    return frozenset(new_vertices), frozenset(new_edges)


class Points:
    """The fingerprint of a record's points."""

    def __init__(self, case: dict) -> None:
        self.a1 = dict(zip(case["point_names"], map(int, case["point_a1"])))
        self.a2 = dict(zip(case["point_names"], map(int, case["point_a2"])))
        self.r = list(map(int, case["point_r"]))
        self.codes: Dict[sp.Expr, int] = {}

    def code(self, p: sp.Expr) -> int:
        if p in self.codes:
            return self.codes[p]
        gens = sorted(p.free_symbols, key=str)
        poly = sp.Poly(p, *gens)
        _, poly = poly.primitive()
        values = []
        for points in (self.a1, self.a2):
            total = 0
            for monomial, coefficient in poly.terms():
                term = int(coefficient) % P
                for gen, exponent in zip(gens, monomial):
                    if exponent:
                        term = term * pow(points[str(gen)], int(exponent), P) % P
                total = (total + term) % P
            values.append(total)
        negative = [(-v) % P for v in values]
        if tuple(negative) < tuple(values):
            values = negative
        self.codes[p] = (values[0] + self.r[0] * values[1]) % P
        return self.codes[p]

    def fingerprint(self, vertices, edges) -> List[str]:
        v_product, e_product = 1, 1
        for p in vertices:
            v_product = v_product * ((self.r[1] + self.code(p)) % P) % P
        for edge in edges:
            p, q = tuple(edge)
            cp, cq = self.code(p), self.code(q)
            e_product = e_product * ((self.r[2] + cp + cq + self.r[3] * cp * cq) % P) % P
        return [str(len(vertices)), str(len(edges)), str(v_product), str(e_product)]


def check_step(case: dict) -> Optional[str]:
    names = {name: sp.Symbol(name) for name in case["xvars"] + case["coeff_vars"]}
    polys = [normal(sp.sympify(text.replace("^", "**"), locals=names)) for text in case["polys"]]
    vertices = frozenset(polys)
    edges = frozenset(frozenset((polys[i], polys[j])) for i, j in case["compat"] if polys[i] != polys[j])
    result = step(vertices, edges, names[case["pivot"]])
    want = case["expect"]
    if result is None:
        return None if want["status"] == "nonlinear" else "nonlinear here, status %s in the file" % want["status"]
    if want["status"] != "ok":
        return "a step here, status %s in the file" % want["status"]
    got = Points(case).fingerprint(*result)
    return None if got == want["fp"] else "graph %s, file %s" % (got[:2], want["fp"][:2])


def check_path(case: dict) -> Optional[str]:
    names = {name: sp.Symbol(name) for name in case["xvars"] + case["coeff_vars"]}
    vertices = set()
    for text in case["polys"]:
        vertices |= facs(sp.sympify(text.replace("^", "**"), locals=names))
    vertices = frozenset(vertices)
    edges = frozenset(frozenset(pair) for pair in itertools.combinations(sorted(vertices, key=str), 2))
    points = Points(case)
    want = case["expect"]
    fingerprints = [points.fingerprint(vertices, edges)]
    score, stop = 0, None
    for k, name in enumerate(case["order"], start=1):
        result = step(vertices, edges, names[name])
        if result is None:
            stop = k
            break
        score += len(vertices)
        vertices, edges = result
        fingerprints.append(points.fingerprint(vertices, edges))
    if (stop is None) != bool(want["complete"]):
        return "complete %s here, %s in the file" % (stop is None, want["complete"])
    if fingerprints != want["fps"]:
        first = next((k for k, (a, b) in enumerate(zip(fingerprints, want["fps"])) if a != b), min(len(fingerprints), len(want["fps"])))
        return "the graphs differ from step %d on" % first
    if stop is None and score != want["score"]:
        return "score %d here, %d in the file" % (score, want["score"])
    if stop is not None and stop != want["stop_step"]:
        return "stops at step %d here, %d in the file" % (stop, want["stop_step"])
    return None


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("reference")
    parser.add_argument("--max-vars", type=int, default=6)
    parser.add_argument("--max-terms", type=int, default=60, help="largest number of terms of an input polynomial")
    parser.add_argument("--limit", type=int, default=0, help="at most this many cases of each kind (0: all)")
    parser.add_argument("--kinds", nargs="*", default=["step", "path"])
    parser.add_argument("--seconds", type=int, default=120, help="time limit of one case")
    args = parser.parse_args(argv)

    started = time.time()
    counts = {kind: [0, 0, 0, 0] for kind in args.kinds}   # checked, differ, skipped, rejected or nonlinear among the checked
    differing = []
    signal.signal(signal.SIGALRM, _alarm)
    for line in open(args.reference, encoding="utf-8"):
        if not line.strip():
            continue
        case = json.loads(line)
        kind = case["kind"]
        if kind not in counts or case.get("rule") != "Clique":
            continue
        tally = counts[kind]
        size = len(case["order"]) if kind == "path" else len(case["xvars"])
        if size > args.max_vars or max(text.count("+") + text.count("-") + 1 for text in case["polys"]) > args.max_terms or \
                (args.limit and tally[0] >= args.limit):
            tally[2] += 1
            continue
        signal.alarm(args.seconds)
        try:
            difference = check_step(case) if kind == "step" else check_path(case)
        except TooSlow:
            tally[2] += 1
            continue
        finally:
            signal.alarm(0)
        tally[0] += 1
        if (kind == "path" and not case["expect"]["complete"]) or (kind == "step" and case["expect"]["status"] != "ok"):
            tally[3] += 1
        if difference:
            tally[1] += 1
            differing.append((case["id"], difference))
    for kind, (checked, differ, skipped, negative) in counts.items():
        print("%-5s %5d checked (%d of them rejected in the file), %d differ, %d skipped (size or time)" % (kind, checked, negative, differ, skipped))
    for name, difference in differing[:12]:
        print("DIFF %s: %s" % (name, difference))
    total = sum(v[0] for v in counts.values())
    print("%d cases, %d differ, %.0f s" % (total, len(differing), time.time() - started))
    return 0 if total > 0 and not differing else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
