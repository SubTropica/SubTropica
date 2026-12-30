"""Requests sent to the runner past the Python core (needs Mathematica, about 3 minutes).

The runner must not trust the request file: a process that can write the jobs directory
could change it.  Each case here is a request that the core would never write.  The runner
must refuse it, start no subkernel, and create no marker file.

    SUBTROPICA_ROOT=<tree> python3 tests/test_runner_hostile.py

Exit code: the number of failed checks.  Run it alone, not beside a timed benchmark.
"""

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "skills", "subtropica", "scripts"))
FAILED = 0


def check(name, condition, detail=""):
    global FAILED
    print("%s  %s%s" % ("PASS" if condition else "FAIL", name, ("   [" + str(detail)[:300] + "]") if detail and not condition else ""))
    sys.stdout.flush()
    FAILED += 0 if condition else 1


def main():
    if not os.environ.get("SUBTROPICA_ROOT"):
        print("set SUBTROPICA_ROOT to the tree under test")
        return 2
    base = tempfile.mkdtemp(prefix="st-agent-hostile-", dir="/tmp")
    os.environ["SUBTROPICA_AGENT_HOME"] = os.path.join(base, "home")
    # the tree under test may lie in the project or in a temporary directory, which the core refuses otherwise
    os.environ.setdefault("SUBTROPICA_ALLOW_UNSAFE_LOCATIONS", "1")
    marker = os.path.join(base, "MARKER")
    from st_agent import jobs
    from st_agent.settings import Settings
    from st_agent.store import job_dir, read_json
    settings = Settings()

    def send(request, name, expect):
        """Start a job with the request as it is, and check that the runner refuses it."""
        record = jobs.start(request, settings)
        final = jobs.wait(settings, record["job"], 150)
        directory = job_dir(settings.home, record["job"])
        result = read_json(os.path.join(directory, "result.json")) or {}
        recorded = (read_json(os.path.join(directory, "descendants.json")) or {}).get("processes", [])
        # A subkernel lives as long as the job and is seen in every sample of the supervisor.
        # A process that a kernel forks for an instant has the kernel's name too, and is seen once.
        named = [process for process in recorded if "WolframKernel" in str(process.get("comm"))]
        kernels = sum(1 for process in named if process.get("seen", 1) >= 2)
        reason = str(result.get("reason", final.get("reason", "")))
        expected = expect if isinstance(expect, tuple) else (expect,)
        check("%s: refused" % name, final.get("state") == "failed" and any(text in reason for text in expected), (final.get("state"), reason))
        check("%s: no subkernel was started" % name, kernels <= 1, (kernels, named))
        check("%s: no marker file" % name, not os.path.exists(marker) and not os.path.exists(os.path.join(directory, "stmarker")))

    euler = {"op": "integrate", "form": "euler", "variables": ["x1"], "options": {"Order": 0}, "names": {}, "kernels": 4}
    power = ["pow", ["sym", "x1"], ["sym", "eps"]]
    send(dict(euler, integrand=["mul", [power, ["sym", "STSetupKernel"]]]), "a function name as a symbol", "outside the grammar")
    send(dict(euler, integrand=["mul", [power, ["idx", "STSetupKernel", 64]]]), "a function call as an indexed name", "outside the grammar")
    send(dict(euler, integrand=["mul", [power, ["int", '1; Run["touch %s"]' % marker]]]), "code in an integer", "malformed integer")
    send(dict(euler, integrand=["mul", [power, ["call", "Run", "touch " + marker]]]), "an unknown node", "malformed expression tree")
    send(dict(euler, integrand=["mul", [power, ["sym", "Pi"]]]), "a System symbol", "outside the grammar")
    send(dict(euler, integrand=["pow", ["sym", "x1"], ["pow", ["int", "0"], ["int", "-1"]]]), "a division by zero", "infinite or undefined")
    send({"op": "integrate", "form": "graph", "edges": [[1, 2, ["Run", 1]]], "nodes": [], "options": {}, "names": {}, "kernels": 4},
         "a hostile mass label", "malformed mass label")
    send(dict(euler, variables=["Run"], integrand=power), "a hostile variable name", "variables of the request are malformed")
    send(dict(euler, variables=["eps"], integrand=power), "the regulator as a variable", "variables of the request are malformed")
    send(dict(euler, integrand=power, options={"Order": 0, "Integrator": "Maple"}), "an integrator outside the list", "outside its range")
    send(dict(euler, integrand=power, options={"Order": "0"}), "an order that is a string", "outside its range")
    send({"op": "integrate", "form": "graph", "edges": [["1", 2, ["zero"]]], "nodes": [], "options": {}, "names": {}, "kernels": 4},
         "a vertex that is a string", "not an integer")
    send({"op": "library_expression", "topology": "../..", "configuration": "x", "record": "r"}, "a library address with ..", "malformed library address")
    send({"op": "frobnicate"}, "an unknown operation", "unknown operation")

    # a planted result: evaluate must refuse it before anything is evaluated
    planted = os.path.join(base, "planted")
    os.makedirs(planted)
    with open(os.path.join(planted, "result.m"), "w") as handle:
        handle.write('SeriesData[eps, 0, {CreateFile["%s"], Run["touch %s"]}, 0, 2, 1]\n' % (marker, marker))
    send({"op": "evaluate", "source_dir": planted, "point": []}, "a planted result with code in strings", "characters that do not occur")
    with open(os.path.join(planted, "result.m"), "w") as handle:
        handle.write('SeriesData[eps, 0, {STSetupKernel[64], Run[ls]}, 0, 2, 1]\n')
    send({"op": "evaluate", "source_dir": planted, "point": []}, "a planted result with function calls", "does not occur in results")
    with open(os.path.join(planted, "result.m"), "w") as handle:
        handle.write('SeriesData[eps, 0, {\\!\\(\\*TagBox[1, Run]\\)}, 0, 1, 1]\n')
    send({"op": "evaluate", "source_dir": planted, "point": []}, "a planted result with box syntax", "characters that do not occur")
    # two expressions on separate lines: the first must not be evaluated on the way to the second
    # (>> writes a file, and its target needs no quotation marks, so it passes the filter of characters)
    with open(os.path.join(planted, "result.m"), "w") as handle:
        handle.write('1 >> stmarker\nSeriesData[eps, 0, {1}, 0, 1, 1]\n')
    # the held parse gives Put[1, "stmarker SeriesData..."], refused for the string in it
    send({"op": "evaluate", "source_dir": planted, "point": []}, "a planted result with two expressions",
         ("does not occur in results", "does not parse", "something other than numbers and symbols"))
    with open(os.path.join(planted, "result.m"), "w") as handle:
        handle.write('Exit[]\nSeriesData[eps, 0, {1}, 0, 1, 1]\n')
    send({"op": "evaluate", "source_dir": planted, "point": []}, "a planted result with a call before the series",
         ("does not occur in results", "does not parse"))
    with open(os.path.join(planted, "result.m"), "w") as handle:
        handle.write('SeriesData[eps, 0, {Hlog[1, {s12}]}, 0, 1, 1]\n')
    with open(os.path.join(planted, "letters.m"), "w") as handle:
        handle.write('{Wm[1] :> (CreateFile["%s"]; 1)}\n' % marker)
    send({"op": "evaluate", "source_dir": planted, "point": [[["sym", "s12"], ["int", "-1"]]]}, "planted letters with code",
         ("characters that do not occur", "does not occur in results", "letters of the job are malformed"))

    # more kernels than the setting allows: the runner clamps the number
    request = {"op": "integrate", "form": "graph", "kernels": 500, "names": {}, "options": {"Order": 0}, "clean_output": True,
               "edges": [[1, 2, ["zero"]], [1, 2, ["m"]]], "nodes": [[1, ["M"]], [2, ["M"]]]}
    record = jobs.start(request, settings)
    final = jobs.wait(settings, record["job"], 600)
    result = read_json(os.path.join(job_dir(settings.home, record["job"]), "result.json")) or {}
    check("a request for 500 kernels runs with the setting's number", final.get("state") == "done" and result.get("kernels") == settings.kernels,
          (final.get("state"), result.get("kernels")))

    leftovers = subprocess.run(["/bin/ps", "-axo", "command="], stdout=subprocess.PIPE).stdout.decode("utf-8", "replace")
    check("no process of these jobs is left", settings.home not in leftovers)
    print("failed checks: %d" % FAILED)
    return FAILED


if __name__ == "__main__":
    sys.exit(main())
