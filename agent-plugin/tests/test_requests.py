"""Tests of the parser and of the request validation (no Mathematica, under a second).

Every hostile case has the reason for which the core must refuse it.  Every refusal
happens in Python, before any process starts.

Run:  python3 tests/test_requests.py        Exit code: the number of failed checks.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "skills", "subtropica", "scripts"))

from st_agent import parser, request as R  # noqa: E402
from st_agent.errors import RequestError  # noqa: E402

LIMITS = {"kernels": 4, "time_limit": 3600, "memory_limit_gb": 16}
BOX = {"form": "graph", "edges": [[1, 2, "0"], [2, 3, "0"], [3, 4, "0"], [1, 4, "0"]], "nodes": [[1, "0"], [2, "0"], [3, "0"], [4, "0"]]}
FAILED = 0


def check(name, condition, detail=""):
    global FAILED
    if not condition:
        print("FAIL  %s   [%s]" % (name, str(detail)[:200]))
    FAILED += 0 if condition else 1


def refused(function, argument, code, name):
    try:
        function(argument)
    except RequestError as error:
        check(name, error.code == code, "refused as %s, expected %s" % (error.code, code))
    else:
        check(name, False, "not refused, expected %s" % code)


def box(**more):
    return dict(BOX, **more)


def euler(integrand, variables=("x1",), **more):
    return dict({"form": "euler", "integrand": integrand, "variables": list(variables)}, **more)


def normalize(request):
    return R.normalize(request, LIMITS, None)


VALID_EXPRESSIONS = [
    "x1^eps x2^eps (1 + x1 + a x2)^(-3 eps)", "-(1-x)^2/x", "3 eps", "4 - 2*eps", "mm[1] + s12*s23", "2(1+x1)", "x1^-3",
    "(1+x1)^(-1/2 - eps)", "1/2", "a^2 b^3", "((a))", "+a", "- - a", "a/b/c", "2^10", "(x1 + x2)^3", "x1^(2 eps - 1)",
    "x1^(eps/2)", "1 + x1 x2 x3", "(a+b)(c+d)",
]

HOSTILE_EXPRESSIONS = [
    ('Run["x"]', "bad_character"), ("a;b", "bad_character"), ("a`b", "bad_character"), ("#1&", "bad_character"), ("a<<b", "bad_character"),
    ("a\u00e9", "bad_character"), ("a\nb", "bad_character"), ("a=1", "bad_character"), ("a@b", "bad_character"), ("a!", "bad_character"),
    ("a.b", "bad_character"), ("{a,b}", "bad_character"), ("a_b", "bad_character"), ("$a", "bad_character"), ("a\\[Alpha]", "bad_character"),
    ("\uff21", "bad_character"), ("2^(10^10)", "exponent_too_large"), ("x^200 y^200", "exponent_too_large"), ("x^(101 eps)", "exponent_too_large"),
    ("x^(1/21)", "exponent_too_large"), ("1/0", "division_by_zero"), ("1/(2-2)", "division_by_zero"), ("x^(1/0)", "division_by_zero"),
    ("0^-1", "division_by_zero"), ("((((2^20)^20)^20)^20)", "number_too_large"), ("x^(a*b)", "bad_exponent"), ("x^(eps^2)", "bad_exponent"),
    ("x^(eps*eps)", "bad_exponent"), ("x^y", "bad_exponent"), ("m[a]", "bad_index"), ("m[100]", "bad_index"), ("m[1", "bad_index"),
    ("m[]", "bad_index"), ("(1+x", "syntax"), ("1+*2", "syntax"), ("f[1][2]", "syntax"), ("a)", "syntax"), ("()", "syntax"), ("", "empty"),
    ("   ", "empty"), ("x" * 40, "name_too_long"), ("9" * 60, "integer_too_long"), ("(1+x1+x2+x3+x4+x5+x6+x7+x8)^20", "too_many_terms"),
    ("(x^20)^20", "degree_too_large"), ("a" + "+a" * 6000, "too_large"), ("(" * 60 + "a" + ")" * 60, "too_deep"), ("a" * 30000, "too_long"),
]

VALID_REQUESTS = [
    box(), box(order=2, dimension="6 - 2 eps", subtraction="Undamped", find_roots=True), box(order=-2), box(integrator="HyperIntica"),
    box(find_roots="Automatic", time_budget=60, memory_budget=2048, label="massless box"), box(label="double box, eps^0 (s12 = -1)"), box(substitutions={"s12": "-1", "s23": "-3/7"}),
    box(substitutions={"s12": -1}), box(substitutions={"s23": "s12*t"}),
    {"form": "graph", "edges": [[1, 2, "m"], [1, 2, 0]], "nodes": [[1, "M"], [2, "M"]], "substitutions": {"mm": "1/2", "MM": "-(1-x)^2/x"}},
    {"form": "graph", "edges": [[1, 2, "m[1]"], [2, 3, "m[2]"], [3, 4, 0], [1, 4, 0]], "nodes": [[1, 0], [2, 0], [3, "M[1]"], [4, "M[2]"]],
     "substitutions": {"s12": "-1", "mm[1]": "3/7", "MM[2]": "s23*t"}},
    {"form": "graph", "edges": [[1, 2, "Subscript[m, 1]"], [1, 2, 0]], "nodes": [[1, 0], [2, 0]]},
    euler("x1^eps (1 + x1)^(-2 eps)"), euler("x1^eps x2^eps (1 + x1 + mm x2 + xi)^(-3 eps)", ("x1", "x2")),
    euler("x1^(eps-1) (1+x1)^(-1-2 eps) a", order=3),
]

HOSTILE_REQUESTS = [
    (box(order=True), "bad_type"), (box(order=99), "out_of_range"), (box(order="0"), "bad_type"), (box(dimension="4"), "bad_dimension"),
    (box(dimension="4-2*eps+mm"), "bad_dimension"), (box(dimension=4), "bad_type"), (box(subtraction="undamped"), "bad_value"),
    (box(find_roots=1), "bad_value"), (box(integrator="HyperInt"), "bad_value"), (box(StopAt="AfterIntegration"), "unknown_key"),
    (box(KernelsAvailable=64), "unknown_key"), (box(edges=[[1, 2, "xi"]]), "bad_label"), (box(edges=[[1, 2, "STSetupKernel[64]"]]), "bad_label"),
    (box(edges=[[1, 2, "m[0]"]]), "bad_label"), (box(edges=[[1, 2, "Pi"]]), "bad_label"), (box(edges=[[1, 2, True]]), "bad_label"),
    (box(edges=[[1, 2, "m[1][2]"]]), "bad_label"), (box(edges=[[1, 2]]), "bad_graph"), (box(edges=[]), "bad_graph"),
    (box(edges=[[1, 200, 0]]), "out_of_range"), (box(edges=[[1, 2, 0]] * 65), "too_large"), (box(nodes=[[9, "0"]]), "bad_graph"),
    ({"form": "graph", "edges": [[1, 2, 0], [3, 4, 0]], "nodes": []}, "bad_graph"), (box(substitutions={"s12": "s12+1"}), "bad_substitution"),
    (box(substitutions={"s12": "s23", "s23": "1"}), "bad_substitution"), (box(substitutions={"mm": "1"}), "bad_substitution"),
    (box(substitutions={"s13x": "1"}), "bad_substitution"), (box(substitutions={"s21": "1"}), "bad_substitution"),
    (box(substitutions={"s19": "1"}), "bad_substitution"), (box(substitutions={"s12": "Pi"}), "refused_name"),
    (box(substitutions={"s12": "STSetupKernel[64]"}), "bad_name"), (box(substitutions={"s12": True}), "bad_type"),
    (box(substitutions=[["s12", "1"]]), "bad_type"), (box(substitutions={"s12": "1/0"}), "division_by_zero"),
    (box(label="a;b"), "bad_label"), (box(time_budget=10 ** 9), "out_of_range"), (box(memory_budget=1), "out_of_range"),
    (euler("x1^eps (1+x1+x9)^(-2 eps)"), "bad_variables"), (euler("x1^eps (1+x1)^(-2 eps) Log"), "refused_name"),
    (euler("x1^eps E"), "refused_name"), (euler("x1^eps delta"), "refused_name"), (euler("x1^eps m[1]"), "bad_name"),
    (euler("x1^eps", ("y",)), "bad_variables"), (euler("x1^eps", ("x1", "x1")), "bad_variables"), (euler("x1^eps", ("x1", "x2")), "bad_variables"),
    (euler("x1^eps prm1"), "refused_name"), (euler("x1^eps", substitutions={"s12": "1"}), "unknown_key"), (euler(["x1"]), "bad_type"),
    ({"form": "cni", "cni": "../../etc"}, "bad_cni"), ({"form": "cni", "cni": "e11|e|:00|0|"}, "unknown_cni"), ({"form": "cni", "cni": 5}, "bad_cni"),
    ({"form": "other"}, "bad_form"), ({}, "bad_form"), ([1, 2], "bad_type"), ("text", "bad_type"),
]

HOSTILE_JSON = [('{"a":1,"a":2}', "duplicate_key"), ('{"a":NaN}', "bad_number"), ('{"a":Infinity}', "bad_number"), ('{"a":', "bad_json"),
                ("[" * 5000, "bad_json"), ("x" * 300000, "too_long")]


def main():
    for text in VALID_EXPRESSIONS:
        try:
            parser.parse(text)
        except RequestError as error:
            check("valid expression %r" % text, False, error.code)
    for text, code in HOSTILE_EXPRESSIONS:
        refused(parser.parse, text, code, "hostile expression %r" % text[:40])
    for position, item in enumerate(VALID_REQUESTS):
        try:
            normalize(item)
        except RequestError as error:
            check("valid request %d" % position, False, "%s: %s" % (error.code, error.message))
    for item, code in HOSTILE_REQUESTS:
        refused(normalize, item, code, "hostile request %r" % (str(item)[:70],))
    for text, code in HOSTILE_JSON:
        refused(R.loads, text, code, "hostile JSON %r" % text[:20])

    # what the translation must contain
    out = normalize(euler("x1^eps x2^eps (1 + x1 + mm x2 + xi)^(-3 eps)", ("x1", "x2")))
    check("names of the user are renamed, also mm and xi", out["names"] == {"prm1": "mm", "prm2": "xi"} and "mm" not in parser.names(out["integrand"]), out["names"])
    out = normalize(box(substitutions={"s12": "-(1-x)^2/x"}))
    right = out["options"]["Substitutions"][0][1]
    check("a name on the right side of a substitution is renamed", parser.names(right) == {"prm1"} and out["names"] == {"prm1": "x"}, parser.names(right))
    lib = {"edges": [[1, 2, "0"], [1, 3, "0"], [2, 4, "0"], [3, 4, "Subscript[m, 1]"]], "nodes": [[1, "0"], [2, "0"], [4, "M"], [3, "0"]]}
    out = R.normalize({"form": "cni", "cni": "e12|e3|e3|e|:000|00|00|1|"}, LIMITS, lib)
    check("a library graph passes the same parser, with Subscript rewritten", out["edges"][3][2] == ["m", 1] and out["kinematic_masses"] == ["MM", "mm[1]"], out["edges"])
    check("loop number of the box", normalize(box())["loops"] == 1)
    check("CleanOutput only up to weight 12", normalize(box(order=8))["clean_output"] is True and
          normalize(euler("x1^eps " * 1 + "(1+x1+x2+x3+x4+x5+x6+x7)^(-2 eps) x2 x3 x4 x5 x6 x7", ["x%d" % i for i in range(1, 8)], order=8))["clean_output"] is False)

    # a product of many powers is not expanded by anybody, so its size is no reason to refuse it
    many = "x1^eps " + " ".join("x%d^eps" % i for i in range(2, 13)) + " " + " ".join("(1 + x%d + a%d x%d)^(-3 eps)" % (i, i, i + 1) for i in range(1, 12))
    try:
        normalize(euler(many, ["x%d" % i for i in range(1, 13)]))
    except RequestError as error:
        check("an Euler integrand with eleven polynomial factors is accepted", False, error.code)
    for substitution, what in (({"s23": "s12*eps"}, "eps"), ({"s23": "s12*x1"}, "the name of a Feynman parameter")):
        refused(normalize, box(substitutions=substitution), "bad_substitution", "a substitution with %s on its right side" % what)
    refused(normalize, {"form": "graph", "edges": [[1, 2, "m"], [1, 2, 0]], "nodes": [[1, "M"], [2, "M[1]"]]}, "bad_graph", "two legs with different masses")
    refused(normalize, {"form": "graph", "edges": [[1, 1, "m"]], "nodes": [[1, "M"]]}, "bad_graph", "one leg with a mass")

    # the PATH that the core searches and hands on: no directory that an agent may be able to write
    from st_agent.settings import safe_path
    project = os.getcwd()
    env = {"PATH": os.pathsep.join(["node_modules/.bin", os.path.join(project, ".venv", "bin"), "/tmp/planted", "/opt/homebrew/bin", "/usr/bin"]),
           "VIRTUAL_ENV": "/somewhere/else/.venv", "CLAUDE_PROJECT_DIR": "/Users/someone/project"}
    env["PATH"] += os.pathsep + "/somewhere/else/.venv/bin" + os.pathsep + "/Users/someone/project/tools"
    kept = safe_path(env).split(os.pathsep)
    check("the filtered PATH drops relative entries, the working directory, the project, a virtual environment and temporary directories",
          not any(entry.startswith(("node_modules", project, "/tmp", "/somewhere/else/.venv", "/Users/someone/project")) for entry in kept), kept)
    check("the filtered PATH keeps the system directories", "/usr/bin" in kept and "/opt/homebrew/bin" in kept and "/bin" in kept, kept)

    # a link inside the project that points to a system directory, and other spellings of
    # the project directory, do not pass; a kept entry is handed on as its real path
    import shutil
    import tempfile
    from st_agent.settings import lies_inside
    here = os.path.dirname(os.path.abspath(__file__))
    fake = tempfile.mkdtemp(prefix=".path-test-", dir=here)   # a "project" outside the temporary directories
    try:
        os.symlink("/usr/sbin", os.path.join(fake, "link"))
        os.makedirs(os.path.join(fake, "bin"))
        spellings = [os.path.join(fake, "link"), os.path.join(fake, "bin")]
        other_case = fake.swapcase()
        if os.path.isdir(other_case):                      # a volume that ignores letter case
            spellings.append(os.path.join(other_case, "bin"))
        if os.path.isdir("/System/Volumes/Data" + fake):   # the second mount point of the data volume
            spellings.append("/System/Volumes/Data" + os.path.join(fake, "bin"))
        env = {"PATH": os.pathsep.join(spellings + ["/usr/bin"]), "CLAUDE_PROJECT_DIR": fake}
        kept = safe_path(env).split(os.pathsep)
        check("the filtered PATH drops a link in the project and every spelling of a project directory (%d spellings)" % len(spellings),
              not any(lies_inside(entry, [fake]) for entry in kept) and not any(entry in kept for entry in spellings), kept)
        check("the filtered PATH hands on real paths", all(entry == os.path.realpath(entry) or entry in ("/usr/local/bin", "/opt/homebrew/bin",
              "/usr/bin", "/bin", "/usr/sbin", "/sbin") for entry in kept), kept)
        check("a path through the link lies inside the project, the system directory itself does not",
              lies_inside(os.path.join(fake, "link", "which"), [fake]) and not lies_inside("/usr/sbin", [fake]))
    finally:
        shutil.rmtree(fake, ignore_errors=True)

    # the terms of the bases of powers that are not expanded are bounded
    refused(lambda text: parser.check_limits(parser.parse(text)), "(1+(1+x1+x2+x3+x4+x5+x6+x7+x8)^20)^(-eps)",
            "too_many_terms", "a huge base under an eps power")
    for name in ("Catalan", "epsilon", "True", "GoldenRatio"):
        refused(normalize, {"form": "euler", "integrand": "x1^(eps-1) (1 + %s x1)^(-2 eps)" % name, "variables": ["x1"]},
                "refused_name", "the parameter name %s" % name)

    counts = (len(VALID_EXPRESSIONS) + len(VALID_REQUESTS), len(HOSTILE_EXPRESSIONS) + len(HOSTILE_REQUESTS) + len(HOSTILE_JSON))
    print("valid cases: %d, hostile cases: %d" % counts)
    print("failed checks: %d" % FAILED)
    return FAILED


if __name__ == "__main__":
    sys.exit(main())
