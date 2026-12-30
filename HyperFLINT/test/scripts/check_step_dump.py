#!/usr/bin/env python3
"""MPL program, Phase 1 item 5: step dumps, sharded resumes and their merge.

Smirnov tst0 runs once with HF_STEP_DUMP. For every dumped step k, the
state is split into shards that either run to the end ("tail") or run step k
alone ("step"), and merge_dumps subtracts the full run's result, or its state
before step k + 1, from the sum of the shards. Every difference must be empty.
The second case repeats this in order 12543 with HF_PER_STEP_CLOSURE=1, whose
shards carry contour signs that cancel only in the sum. Last, the refusals: a
merge of an incomplete partition, a dump of another integrand, an until_step
outside the remaining steps, a truncated dump, a whole dump summed twice, a
resume writing over its own dump, a fractional shard index and a written
partial sum; and a two-level sharding merged level by level.

Usage: check_step_dump.py HYPERFLINT TST0_TXT MZV_JSON WORKDIR
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

binary, fixture, mzv, workdir = sys.argv[1:5]
integrand = " ".join(Path(fixture).read_text().split())
base_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "OMP_NUM_THREADS": "2"}
failures = []


def call(req: dict, env: dict) -> dict:
    p = subprocess.run([binary, "eval-json"], input=json.dumps(req), capture_output=True,
                       text=True, env=env, timeout=600)
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        return {"error": f"exit {p.returncode}: {p.stdout[-200:]} {p.stderr[-200:]}"}


def case(name: str, order: str, shards: int, extra_env: dict) -> None:
    work = Path(workdir) / name
    shutil.rmtree(work, ignore_errors=True)
    dumps = work / "dumps"
    dumps.mkdir(parents=True)
    env = dict(base_env, **extra_env)
    req = {"op": "hyperflint", "f": integrand, "vars": ["t1", "t2", "t3", "t4", "t5"],
           "vars_int": ["t" + c for c in order], "mzv_data_path": mzv}
    full = call(req, dict(env, HF_STEP_DUMP=str(dumps)))
    if "result" not in full:
        failures.append(f"{name}: full run: {full.get('error')}")
        return
    n = len(order)
    for k in range(1, n):
        for mode in ("tail", "step"):
            outs = []
            for r in range(shards):
                out = work / f"{mode}_{k}_{r}.jsonl"
                resume = {"dump": str(dumps / f"step_{k}.jsonl"), "shard": r,
                          "shards": shards, "write": str(out)}
                if mode == "step" and k < n - 1:
                    resume["until_step"] = k
                resp = call(dict(req, resume=resume), env)
                if "error" in resp or resp.get("failed"):
                    why = resp.get("error") or resp.get("reason")
                    failures.append(f"{name} {mode} k={k} r={r}: {why}")
                outs.append(str(out))
            want = (dumps / "result.jsonl") if (mode == "tail" or k == n - 1) \
                else (dumps / f"step_{k + 1}.jsonl")
            diff = call({"op": "merge_dumps", "dumps": outs, "minus": [str(want)]}, env)
            if diff.get("n_terms") != 0:
                failures.append(f"{name} {mode} k={k}: difference has "
                                f"{diff.get('n_terms')} terms ({diff.get('error')})")


def refusals() -> None:
    """What a dump must refuse: a partial partition, another integrand, a bad until_step,
    a truncated file."""
    work = Path(workdir) / "tst0_45123"
    dumps = work / "dumps"
    req = {"op": "hyperflint", "f": integrand, "vars": ["t1", "t2", "t3", "t4", "t5"],
           "vars_int": ["t4", "t5", "t1", "t2", "t3"], "mzv_data_path": mzv}
    tails = [str(work / f"tail_2_{r}.jsonl") for r in range(2)]
    half = call({"op": "merge_dumps", "dumps": tails[:1], "minus": [str(dumps / "result.jsonl")]},
                base_env)
    if "error" not in half:
        failures.append("refusals: a merge of shard 0 of 2 alone was accepted")
    ok = call({"op": "merge_dumps", "dumps": tails[:1], "partial": True}, base_env)
    if "result" not in ok:
        failures.append(f"refusals: \"partial\": true was refused: {ok.get('error')}")
    other = dict(req, f="1/((1+t1)^2*(1+t2)^2*(1+t3)^2*(1+t4)^2*(1+t5)^2)",
                 resume={"dump": str(dumps / "step_2.jsonl"), "shard": 0, "shards": 1})
    if "error" not in call(other, base_env):
        failures.append("refusals: a dump of another integrand was accepted")
    for bad in (0, 4, 9):
        r = call(dict(req, resume={"dump": str(dumps / "step_2.jsonl"), "until_step": bad,
                                   "write": str(work / "bad.jsonl")}), base_env)
        if "error" not in r:
            failures.append(f"refusals: until_step {bad} from step 2 of 5 was accepted")
    lines = (dumps / "step_3.jsonl").read_text().splitlines(keepends=True)
    cut = work / "truncated.jsonl"
    cut.write_text("".join(lines[:-1]))
    r = call(dict(req, resume={"dump": str(cut), "shard": 0, "shards": 1}), base_env)
    if "error" not in r:
        failures.append("refusals: a truncated dump was accepted")
    twice = call({"op": "merge_dumps", "dumps": [str(dumps / "result.jsonl")] * 2}, base_env)
    if "error" not in twice:
        failures.append("refusals: a whole dump summed with itself was accepted")
    r = call(dict(req, resume={"dump": str(dumps / "step_2.jsonl"),
                               "write": str(dumps / "step_2.jsonl")}), base_env)
    if "error" not in r:
        failures.append("refusals: a resume writing over its own dump was accepted")
    r = call(dict(req, resume={"dump": str(dumps / "step_2.jsonl"), "shard": 1.5,
                               "shards": 2}), base_env)
    if "error" not in r:
        failures.append("refusals: a shard index of 1.5 was accepted")
    r = call({"op": "merge_dumps", "dumps": tails[:1], "partial": True,
              "write": str(work / "partial.jsonl")}, base_env)
    if "error" not in r:
        failures.append("refusals: a partial sum was written as a dump")


def nested() -> None:
    """Two levels: shard 0 of 2 of step 2 runs step 2 alone, its state is split again into 2
    shards that run to the end; their merge, the part of shard 0, and shard 1 run to the end
    then merge to the full result."""
    work = Path(workdir) / "tst0_45123"
    dumps = work / "dumps"
    req = {"op": "hyperflint", "f": integrand, "vars": ["t1", "t2", "t3", "t4", "t5"],
           "vars_int": ["t4", "t5", "t1", "t2", "t3"], "mzv_data_path": mzv}
    first = work / "nested_first.jsonl"
    r = call(dict(req, resume={"dump": str(dumps / "step_2.jsonl"), "shard": 0, "shards": 2,
                               "until_step": 2, "write": str(first)}), base_env)
    if "state_written" not in r:
        failures.append(f"nested: no state written ({r.get('error')})")
        return
    leaves = []
    for q in range(2):
        leaf = work / f"nested_leaf_{q}.jsonl"
        call(dict(req, resume={"dump": str(first), "shard": q, "shards": 2,
                               "write": str(leaf)}), base_env)
        leaves.append(str(leaf))
    part0 = work / "nested_part0.jsonl"
    m = call({"op": "merge_dumps", "dumps": leaves, "write": str(part0)}, base_env)
    if "result" not in m:
        failures.append(f"nested: leaves did not merge ({m.get('error')})")
        return
    lone = call({"op": "merge_dumps", "dumps": [str(part0)], "minus": [str(dumps / "result.jsonl")]},
                base_env)
    if "error" not in lone:
        failures.append("nested: shard 0's part alone passed for the whole result")
    diff = call({"op": "merge_dumps", "dumps": [str(part0), str(work / "tail_2_1.jsonl")],
                 "minus": [str(dumps / "result.jsonl")]}, base_env)
    if diff.get("n_terms") != 0:
        failures.append(f"nested: the two levels do not merge to the result "
                        f"({diff.get('n_terms')} terms, {diff.get('error')})")


case("tst0_45123", "45123", 2, {})
case("tst0_12543_per_step", "12543", 3, {"HF_PER_STEP_CLOSURE": "1"})
refusals()
nested()
if failures:
    print("FAIL:\n  " + "\n  ".join(failures))
    sys.exit(1)
print("step_dump: all OK")
