"""Tests of the plugin with a real kernel: doctor, values, evaluation, cancel.

They need Mathematica, SubTropica 2.0 and ginsh, and take about ten minutes on four kernels.
Run them one at a time and never beside a timed benchmark:

    SUBTROPICA_ROOT=<tree> python3 tests/test_kernel.py [names of tests ...]

The tree should be the public layout (no PassarinoVeltman.wl), so that one-loop integrals
integrate.  The tests use a data directory of their own.  Exit code: the number of failed
checks.

References of the values:
* massless box: the textbook closed form
  (1/(s t)) (4/eps^2 - 2 (ln(-s) + ln(-t))/eps + 2 ln(-s) ln(-t) - 4 pi^2/3), with the
  factor exp(eps EulerGamma) per loop that SubTropica's default normalization has;
* massless double box at s = -1, t = -3/7: the ancillary file of arXiv:2611.39615, with
  B^(L) = (-1)^(L+1) x^(1 + L eps) times the value of STIntegrate (numbers below);
* Euler integral: Integrate[x^(eps-1) (1 + a x)^(-2 eps), {x, 0, Infinity}] = a^(-eps) Beta[eps, eps].
"""

import json
import math
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "skills", "subtropica", "scripts")
sys.path.insert(0, SCRIPTS)
FAILED = 0

BOX = {"form": "graph", "edges": [[1, 2, "0"], [2, 3, "0"], [3, 4, "0"], [1, 4, "0"]],
       "nodes": [[1, "0"], [2, "0"], [3, "0"], [4, "0"]]}
# two-loop planar ladder: rails 1-2-3 and 4-5-6, rungs 1-4, 2-5, 3-6; legs on 1, 4, 6, 3
DOUBLE_BOX = {"form": "graph",
              "edges": [[1, 2, "0"], [2, 3, "0"], [4, 5, "0"], [5, 6, "0"], [1, 4, "0"], [2, 5, "0"], [3, 6, "0"]],
              "nodes": [[1, "0"], [4, "0"], [6, "0"], [3, "0"]]}
# values of STIntegrate for the double box at s12 = -1, s23 = -3/7, eps^-4 .. eps^0, from the
# ancillary file of arXiv:2611.39615 (computed by tests of the v2 plan, stage 6)
DOUBLE_BOX_POINT = {"s12": "-1", "s23": "-3/7"}


def check(name, condition, detail=""):
    global FAILED
    print("%s  %s%s" % ("PASS" if condition else "FAIL", name, ("   [" + str(detail)[:400] + "]") if detail and not condition else ""))
    sys.stdout.flush()
    FAILED += 0 if condition else 1


def close(a, b, tolerance=1e-8):
    return abs(a - b) <= tolerance * (1 + abs(b))


def coefficients(evaluation):
    return {row["eps_power"]: complex(float(row["re"]), float(row["im"])) for row in evaluation.get("coefficients", [])}


def run(api, jobs, settings, request, seconds):
    if os.environ.get("ST_TEST_REUSE"):  # reuse a finished job with the same label (to repeat an evaluation only)
        for row in jobs.listing(settings):
            directory = os.path.join(settings.home, "jobs", row["job"])
            stored = json.load(open(os.path.join(directory, "request.json")))
            if row["state"] == "done" and stored.get("op") == "integrate" and stored.get("label") == request.get("label"):
                return {"job": row["job"], "state": "done"}, jobs.status(settings, row["job"])
    record = api.integrate(request)
    if record.get("state") not in ("running", "starting"):
        return record, record
    final = jobs.wait(settings, record["job"], seconds)
    return record, final


def test_doctor(api, jobs, settings):
    report = api.doctor()
    check("doctor: the installation is in order", report.get("ok") is True, report.get("problems"))
    kernel = report.get("kernel", {})
    check("doctor: the kernel reports a supported version and the library", str(kernel.get("version", "")).startswith("2.") and kernel.get("library_entries", 0) > 1000, kernel)
    print("      version %s, integrator %s, %s entries, kernel call %s s" % (kernel.get("version"), kernel.get("integrator"), kernel.get("library_entries"), kernel.get("seconds")))


def test_box(api, jobs, settings):
    record, final = run(api, jobs, settings, dict(BOX, label="massless box"), 600)
    check("box: the job ends done", final.get("state") == "done", final)
    out = api.result(record["job"])
    summary = out.get("summary", {})
    check("box: the result is an integrated series from eps^-2 through eps^0",
          summary.get("kind") == "series" and summary.get("source") == "integrated" and summary.get("series_from") == -2 and summary.get("series_through") == 0, summary)
    check("box: the summary explains the symbols and the call", "s12" in summary.get("symbols", {}) and summary.get("call", "").startswith("STIntegrate["), summary.get("symbols"))
    print("      route %s; %s s; call %s" % (summary.get("route"), summary.get("integrate_seconds"), summary.get("call", "")[:100]))
    s, t = -1.0, -3.0 / 7.0
    value = coefficients(api.evaluate(record["job"], {"s12": "-1", "s23": "-3/7"}))
    ls, lt = math.log(-s), math.log(-t)
    exact = {-2: 4 / (s * t), -1: -2 * (ls + lt) / (s * t), 0: (2 * ls * lt - 4 * math.pi ** 2 / 3) / (s * t)}
    check("box: the values agree with the closed form at s12 = -1, s23 = -3/7",
          all(k in value and close(value[k].real, exact[k]) and abs(value[k].imag) < 1e-8 for k in exact), (value, exact))
    physical = api.evaluate(record["job"], {"s12": "3/7", "s23": "-1"})
    check("box: a point that is not Euclidean is refused", physical.get("ok") is False and physical.get("not_euclidean") is True, physical)
    missing = api.evaluate(record["job"], {"s12": "-1"})
    check("box: a point that leaves a symbol without a value is refused", missing.get("ok") is False, missing)
    return record["job"]


def test_substitution(api, jobs, settings):
    # the box with s23 expressed through a variable x of the user: s23 -> s12 * x
    record, final = run(api, jobs, settings, dict(BOX, substitutions={"s23": "s12*x"}, label="box with a substitution"), 600)
    check("substitution: the job ends done", final.get("state") == "done", final)
    summary = api.result(record["job"]).get("summary", {})
    check("substitution: the name x of the user is renamed and reported", summary.get("names") == {"prm1": "x"}, summary.get("names"))
    value = coefficients(api.evaluate(record["job"], {"s12": "-1", "x": "3/7"}))
    s, t = -1.0, -3.0 / 7.0
    exact0 = (2 * math.log(-s) * math.log(-t) - 4 * math.pi ** 2 / 3) / (s * t)
    check("substitution: the value equals that of the box at the corresponding point", 0 in value and close(value[0].real, exact0), (value, exact0))


def test_euler(api, jobs, settings):
    request = {"form": "euler", "integrand": "x1^(eps-1) (1 + mm x1)^(-2 eps)", "variables": ["x1"], "order": 1, "label": "Beta function"}
    record, final = run(api, jobs, settings, request, 600)
    check("euler: the job ends done", final.get("state") == "done", final)
    summary = api.result(record["job"]).get("summary", {})
    check("euler: the parameter that the user calls mm is renamed", summary.get("names") == {"prm1": "mm"}, summary.get("names"))
    a = 2.0
    value = coefficients(api.evaluate(record["job"], {"mm": "2"}))
    exact = {-1: 2.0, 0: -2 * math.log(a), 1: math.log(a) ** 2 - math.pi ** 2 / 3}
    check("euler: the values agree with a^(-eps) Beta[eps, eps] at a = 2",
          all(k in value and close(value[k].real, exact[k]) for k in exact), (value, exact))


def _number(tree, values):
    """The value of a syntax tree of the plugin's parser at a point (floats)."""
    kind = tree[0]
    if kind == "int":
        return float(tree[1])
    if kind == "sym":
        return values[tree[1]]
    if kind == "idx":
        return values["%s[%d]" % (tree[1], tree[2])]
    if kind == "add":
        return sum(_number(child, values) for child in tree[1])
    if kind == "mul":
        product = 1.0
        for child in tree[1]:
            product *= _number(child, values)
        return product
    return _number(tree[1], values) ** _number(tree[2], values)


def test_bubble(api, jobs, settings):
    """The statement of the summary about the normalization, checked by a numerical integral.

    For a graph the value is the prefactor times the integral of the integrand with the
    measure dx1/x1 dx2/x2 and one variable set to 1.  For the bubble with one massive line
    this is a one-dimensional integral, which converges at a small positive eps.
    """
    from st_agent import parser
    request = {"form": "graph", "edges": [[1, 2, "m"], [1, 2, "0"]], "nodes": [[1, "M"], [2, "M"]], "order": 4, "label": "bubble"}
    record, final = run(api, jobs, settings, request, 900)
    check("bubble: the job ends done", final.get("state") == "done", final)
    summary = api.result(record["job"]).get("summary", {})
    check("bubble: the symbols are the squares mm and MM", set(summary.get("symbols", {})) == {"mm", "MM"}, summary.get("symbols"))
    check("bubble: the prefactor is exp(eps EulerGamma) Gamma(eps)", summary.get("prefactor") == "E^(eps*EulerGamma)*Gamma[eps]", summary.get("prefactor"))
    point = {"mm": "1", "MM": "-1/2"}
    value = coefficients(api.evaluate(record["job"], point))
    check("bubble: a series from eps^-1 through eps^4", sorted(value) == [-1, 0, 1, 2, 3, 4], sorted(value))
    eps = 0.05
    series = sum(value[k].real * eps ** k for k in value)
    tree = parser.parse(summary["integrand"].replace("[", "(").replace("]", ")") if "Sqrt" in summary.get("integrand", "") else summary["integrand"])
    numbers = {"mm": 1.0, "MM": -0.5, "eps": eps}

    def f(x1):  # the gauge x2 = 1, the measure dx1/x1
        return _number(tree, dict(numbers, x1=x1, x2=1.0)) / x1

    # x1 = u/(1-u) maps (0, 1) to (0, Infinity); composite Simpson rule
    n, total = 20000, 0.0
    for i in range(1, n):
        u = i / n
        total += (4 if i % 2 else 2) * f(u / (1 - u)) / (1 - u) ** 2
    integral = total / (3 * n)
    direct = math.exp(eps * 0.5772156649015329) * math.gamma(eps) * integral
    print("      at eps = %g: series %.8f, prefactor times the numerical integral %.8f" % (eps, series, direct))
    check("bubble: the series equals the prefactor times the integral with the measure dx/x (to 1e-4)", close(series, direct, 1e-4), (series, direct))


def test_two_routes(api, jobs, settings):
    """The box with two massive legs of TUTORIAL.md on both subtraction routes.

    The two routes are different computations of the same integral, and their values must
    agree at a Euclidean point.
    """
    box2m = {"form": "graph", "edges": [[1, 2, "0"], [1, 3, "0"], [2, 4, "0"], [3, 4, "m"]],
             "nodes": [[1, "0"], [2, "0"], [4, "m"], [3, "m"]]}
    point = {"s12": "-1", "s23": "-3/7", "mm": "2/3"}
    record, final = run(api, jobs, settings, dict(box2m, subtraction="Undamped", label="box2m undamped"), 900)
    check("two routes: the undamped job ends done", final.get("state") == "done", final)
    summary = api.result(record["job"]).get("summary", {})
    print("      route %s; %s s" % (summary.get("route", "")[:150], summary.get("integrate_seconds")))
    value = coefficients(api.evaluate(record["job"], point))
    record2, final2 = run(api, jobs, settings, dict(box2m, subtraction="Damped", label="box2m damped"), 900)
    check("two routes: the damped job ends done", final2.get("state") == "done", final2)
    reference = coefficients(api.evaluate(record2["job"], point))
    check("two routes: the values agree at a Euclidean point",
          len(reference) >= 3 and all(k in value and abs(value[k] - reference[k]) <= 1e-8 * (1 + abs(reference[k])) for k in reference), (value, reference))


def test_letters(api, jobs, settings):
    """A result with square-root letters: the triangle with three off-shell legs.

    Its value contains the square root of the Kallen function, which the package writes as
    letters Wm[i], Wp[i] whose definitions live in the kernel that computed them.  The
    plugin stores them (letters.m), so that a later kernel can evaluate the series.  The
    reference is a numerical integral of the integrand that the summary states: the
    triangle is finite, so at eps = 0 the value is the prefactor times a two-dimensional
    integral with the measure dx1/x1 dx2/x2 and x3 = 1.
    """
    request = {"form": "graph", "edges": [[1, 2, "0"], [2, 3, "0"], [1, 3, "0"]],
               "nodes": [[1, "M[1]"], [2, "M[2]"], [3, "M[3]"]], "label": "three-mass triangle"}
    record, final = run(api, jobs, settings, request, 900)
    check("letters: the job ends done", final.get("state") == "done", final)
    summary = api.result(record["job"]).get("summary", {})
    check("letters: the result has square-root letters", summary.get("square_root_letters", 0) > 0, summary.get("square_root_letters"))
    print("      %s letters; prefactor %s; integrand %s" % (summary.get("square_root_letters"), summary.get("prefactor"), summary.get("integrand", "")[:120]))
    point = {"MM[1]": "-1", "MM[2]": "-2", "MM[3]": "-3"}
    evaluation = api.evaluate(record["job"], point)
    value = coefficients(evaluation)
    check("letters: a later kernel evaluates the series with its letters", evaluation.get("ok") is True and 0 in value, evaluation)
    check("letters: the series starts at eps^0 (the integral is finite)", summary.get("series_from") == 0, summary.get("series_from"))
    # three propagators: the package's normalization has the sign (-1)^3, which the prefactor states
    check("letters: the prefactor is -exp(eps EulerGamma) Gamma(1 + eps)", summary.get("prefactor") == "-(E^(eps*EulerGamma)*Gamma[1 + eps])", summary.get("prefactor"))
    # Reference: at eps = 0 the stated integral is, with x3 = 1 and the measure dx1/x1 dx2/x2,
    # Integrate[1/((x1 + x2 + 1) (x1 + 2 x1 x2 + 3 x2)), {x1, 0, Infinity}, {x2, 0, Infinity}]
    # = 1.254138667411437 (Mathematica's NIntegrate with 25 digits of working precision,
    # 2026-12-28), and the prefactor is -1 there.
    check("letters: the integrand is the stated Feynman parametrization",
          summary.get("integrand") == "x1*x2*x3*(x1 + x2 + x3)^(-1 + 2*eps)*(-(x1*x3*MM[1]) - x1*x2*MM[2] - x2*x3*MM[3])^(-1 - eps)", summary.get("integrand"))
    reference = -1.254138667411437
    print("      eps^0 coefficient %.15f %+.1ei, reference %.15f" % (value.get(0, 0).real, value.get(0, 0).imag, reference))
    check("letters: the value equals the prefactor times the numerical integral of the stated integrand (to 1e-10)",
          0 in value and close(value[0].real, reference, 1e-10) and abs(value[0].imag) < 1e-10, (value.get(0), reference))
    if evaluation.get("other_signs"):
        others = [complex(float(rows[0]["re"]), float(rows[0]["im"])) for rows in evaluation["other_signs"] if rows]
        check("letters: the value does not depend on the contour symbols", all(abs(other - value[min(value)]) < 1e-8 for other in others), others)


def test_library(api, jobs, settings):
    """Stored expressions of the library, in both forms in which the records keep them."""
    from st_agent import library
    index = library.load_index(settings.root, settings.home)
    compressed = inputform = None
    for row in index["entries"]:
        if not row.get("has_result"):
            continue
        path = os.path.join(settings.root, "library-bundled", row["topology_dir"], row["config_dir"], "results.json")
        stored = json.load(open(path)).get("Results", {})
        first = stored.get(row["result_ids"][0], {}) if row.get("result_ids") else {}
        if compressed is None and "resultCompressed" in first:
            compressed = row["cni"]
        if inputform is None and "resultCompressed" not in first and "resultInputForm" in first:
            inputform = row["cni"]
        if compressed and inputform:
            break
    check("library: the index has a record of each storage form", bool(compressed) and bool(inputform), (compressed, inputform))
    for name, cni in (("compressed", compressed), ("InputForm", inputform)):
        entry = api.library_get(cni, expression=True, max_chars=3000)
        text = entry.get("expression", "")
        check("library: the stored expression of a %s record comes back as an expression (%s)" % (name, cni),
              bool(text) and not text.lstrip().startswith("HoldComplete"), (entry.get("expression_note"), text[:120]))
    box = api.library_get("e12|e3|e3|e|:000|00|00|0|")
    check("library: the massless box has its graph and references", box.get("cni") == "e12|e3|e3|e|:000|00|00|0|" and box.get("references"), list(box)[:8])


def test_version_gate(api, jobs, settings):
    """The released 1.2.16 is refused, with a message that names the supported versions."""
    old = os.environ.get("ST_TEST_OLD_ROOT", "")
    if not os.path.isfile(os.path.join(old, "SubTropica.wl")):
        check("version gate: ST_TEST_OLD_ROOT names a tree of 1.2.16", False, old)
        return
    environment = dict(os.environ, SUBTROPICA_ROOT=old)
    done = subprocess.run([sys.executable, os.path.join(SCRIPTS, "subtropica.py"), "doctor"], env=environment, stdout=subprocess.PIPE, timeout=300)
    report = json.loads(done.stdout.decode())
    check("version gate: doctor refuses 1.2.16 and names the supported versions",
          report.get("ok") is False and any("2.0 or later" in problem for problem in report.get("problems", [])), report.get("problems"))


def test_euclidean(api, jobs, settings):
    """The Euclidean test covers factors without eps in the exponent, and says what is missing."""
    request = {"form": "euler", "integrand": "x1^(eps-1) (1 + x1)^(-2 eps) (1 + a x1)^(-1)", "variables": ["x1"], "label": "pole test"}
    record, final = run(api, jobs, settings, request, 600)
    check("euclidean: the job ends done", final.get("state") == "done", final)
    negative = api.evaluate(record["job"], {"a": "-2"})
    check("euclidean: a point that puts a pole on the contour is refused", negative.get("ok") is False and negative.get("not_euclidean") is True, negative)
    positive = api.evaluate(record["job"], {"a": "2"})
    check("euclidean: a point with positive coefficients is evaluated", positive.get("ok") is True, positive)
    # a sum that hides a pole: (2 - a x1)/(1 - a x1) has exponent 1 as a factor, and no test covers it
    hidden = {"form": "euler", "integrand": "x1^(eps-1) (1 + x1)^(-1-3 eps) (1 + (1 - a x1)^(-1))", "variables": ["x1"], "label": "pole inside a sum"}
    record, final = run(api, jobs, settings, hidden, 600)
    summary = api.result(record["job"]).get("summary", {}) if final.get("state") == "done" else {}
    if final.get("state") == "done":
        check("euclidean: a sum with a pole has no Euclidean test", str(summary.get("euclidean_test", "")).startswith("not available"), summary.get("euclidean_test"))
        for value in ("2", "-2"):
            answer = api.evaluate(record["job"], {"a": value})
            check("euclidean: and its result is not evaluated at a = %s" % value, answer.get("ok") is False and answer.get("not_euclidean") is True, answer)
    else:
        check("euclidean: a sum with a pole ends without a result that could be evaluated", final.get("state") in ("failed",), final)
    bubble = {"form": "graph", "edges": [[1, 2, "m"], [1, 2, "0"]], "nodes": [[1, "M"], [2, "M"]], "label": "bubble for the missing value"}
    record, final = run(api, jobs, settings, bubble, 600)
    missing = api.evaluate(record["job"], {"MM": "-1"})
    check("euclidean: a point without mm is refused as a missing value, by name", missing.get("ok") is False and "mm" in str(missing.get("missing")), missing)


def test_double_box(api, jobs, settings):
    record, final = run(api, jobs, settings, dict(DOUBLE_BOX, label="massless double box"), 1800)
    check("double box: the job ends done", final.get("state") == "done", final)
    summary = api.result(record["job"]).get("summary", {})
    check("double box: an integrated series from eps^-4", summary.get("source") == "integrated" and summary.get("series_from") == -4, summary)
    print("      route %s; %s s" % (summary.get("route"), summary.get("integrate_seconds")))
    value = coefficients(api.evaluate(record["job"], DOUBLE_BOX_POINT))
    reference = REFERENCE_DOUBLE_BOX
    check("double box: the values agree with arXiv:2611.39615 at s12 = -1, s23 = -3/7",
          all(k in value and close(value[k].real, reference[k]) for k in reference), (value, reference))


def test_cancel(api, jobs, settings):
    # a three-loop ladder runs for many minutes: cancel it during the integration
    top, bottom = [1, 2, 3, 4], [5, 6, 7, 8]
    edges = [[top[i], top[i + 1], "0"] for i in range(3)] + [[bottom[i], bottom[i + 1], "0"] for i in range(3)] + [[top[i], bottom[i], "0"] for i in range(4)]
    request = {"form": "graph", "edges": edges, "nodes": [[1, "0"], [5, "0"], [8, "0"], [4, "0"]], "label": "three-loop ladder, to cancel"}
    record = api.integrate(request)
    check("cancel: the long job starts", record.get("state") in ("running", "starting"), record)
    second = api.integrate(dict(BOX, label="second job"))
    check("cancel: a second integration is refused meanwhile", second.get("state") == "refused" and second.get("running_job") == record["job"], second)
    time.sleep(75)
    directory = os.path.join(settings.home, "jobs", record["job"])
    recorded = json.load(open(os.path.join(directory, "descendants.json")))["processes"]
    table = subprocess.run(["/bin/ps", "-axo", "pid=,ppid=,pgid=,sess=,comm="], stdout=subprocess.PIPE).stdout.decode("utf-8", "replace")
    pids = {process["pid"] for process in recorded}
    print("      processes of the job after 75 s (pid ppid pgid sess program):")
    for line in table.splitlines():
        parts = line.split(None, 4)
        if parts and parts[0].isdigit() and int(parts[0]) in pids:
            print("        %s" % " ".join(parts[:4] + [os.path.basename(parts[4])]))
    status = api.status(record["job"])
    print("      state before the cancel: %s, memory %s MB, progress %s" % (status.get("state"), status.get("memory_mb"), status.get("progress")))
    api.cancel(record["job"])
    final = jobs.wait(settings, record["job"], 90)
    check("cancel: the job ends cancelled", final.get("state") == "cancelled", final)
    time.sleep(1)
    from st_agent import procs
    alive = procs.alive(json.load(open(os.path.join(directory, "descendants.json")))["processes"])
    check("cancel: no recorded process of the job is alive", alive == [], alive)
    # independent of the supervisor's list: no process has the temporary directory of the job
    environment = subprocess.run(["/bin/ps", "eww", "-axo", "pid=,command="], stdout=subprocess.PIPE).stdout.decode("utf-8", "replace")
    left = [line[:120] for line in environment.splitlines() if record["job"] in line]
    check("cancel: no process carries the job's directory in its command line or environment", left == [], left)
    check("cancel: the scratch directories are gone", not os.path.exists(os.path.join(directory, "integrands")))


REFERENCE_DOUBLE_BOX = {}
TESTS = {"doctor": test_doctor, "box": test_box, "bubble": test_bubble, "substitution": test_substitution, "euler": test_euler,
         "two_routes": test_two_routes, "letters": test_letters, "library": test_library, "version_gate": test_version_gate,
         "euclidean": test_euclidean,
         "double_box": test_double_box, "cancel": test_cancel}


def main(argv):
    if not os.environ.get("SUBTROPICA_ROOT"):
        print("set SUBTROPICA_ROOT to the tree under test")
        return 2
    os.environ.setdefault("SUBTROPICA_AGENT_HOME", tempfile.mkdtemp(prefix="st-agent-kernel-", dir="/tmp"))
    # the tree under test may lie in the project or in a temporary directory, which the core refuses otherwise
    os.environ.setdefault("SUBTROPICA_ALLOW_UNSAFE_LOCATIONS", "1")
    reference_file = os.path.join(HERE, "reference_double_box.json")
    if os.path.exists(reference_file):
        REFERENCE_DOUBLE_BOX.update({int(k): float(v) for k, v in json.load(open(reference_file)).items()})
    from st_agent import api, jobs
    from st_agent.settings import Settings
    settings = Settings()
    print("tree %s; data directory %s; %d kernels" % (settings.root, settings.home, settings.kernels))
    for name in (argv or list(TESTS)):
        print("--- %s" % name)
        started = time.time()
        try:
            TESTS[name](api, jobs, settings)
        except Exception as error:  # a test that crashes is a failed check
            check("%s: ran without an exception" % name, False, "%s: %s" % (type(error).__name__, error))
        print("      (%d s)" % (time.time() - started))
    print("failed checks: %d" % FAILED)
    return FAILED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
