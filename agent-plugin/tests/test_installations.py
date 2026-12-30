"""Installations of SubTropica that a user can have (test T6), and copies of the plugin (T8).

Each case gets a home directory and a Wolfram user directory of its own, so that no saved
configuration and no installed paclet of the user has an effect, and nothing of the user
changes.  The kernel ignores HOME when it looks for its user directory; WOLFRAM_USERBASE
moves it, and the first check of every case asks the kernel.  The new directory links the
Wolfram licence directory of the user and contains nothing else of theirs.

    SUBTROPICA_SOURCE=<checkout with the engine's binaries> python3 tests/test_installations.py [cases ...]

    paclets    the two release paclets, laid out as in .github/workflows/release-paclet.yml,
               found without any setting
    core       the core paclet alone, without the engine's add-on
    checkout   SUBTROPICA_ROOT names the checkout
    pointer    a checkout in which a Git LFS pointer stands in place of the engine
    other      the two release paclets, and a saved configuration that names an engine of
               another version (a checkout ignores that setting and uses its own engine);
               needs ST_TEST_OLD_ENGINE, the path of such a binary

Further variables: ST_TEST_SCRIPTS, the scripts directory of another copy of the plugin (an
installed one, or the skill directory alone), and ST_TEST_PYTHON, the interpreter that runs
the command (default: this one).  The cases `paclets`, `core`, `checkout` and `other` also
integrate the massless box on SUBTROPICA_MAX_KERNELS kernels and compare it with the
closed form; ST_TEST_DOCTOR_ONLY=1 leaves that out.  Exit code: the number of failed checks.
"""

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.environ.get("ST_TEST_SCRIPTS") or os.path.join(os.path.dirname(HERE), "skills", "subtropica", "scripts")
PYTHON = os.environ.get("ST_TEST_PYTHON") or sys.executable
SOURCE = os.environ.get("SUBTROPICA_SOURCE", "")
CORE_FILES = ("PacletInfo.wl", "SubTropica.wl", "HyperIntica.wl", "mzv.wl", "PolynomialQuotientFF.wl", "Kernel/init.m", "LICENSE", "LICENSE-DATA")
CORE_DIRECTORIES = ("library-bundled", "ui", "Documentation")
BOX = {"form": "graph", "edges": [[1, 2, "0"], [2, 3, "0"], [3, 4, "0"], [1, 4, "0"]],
       "nodes": [[1, "0"], [2, "0"], [3, "0"], [4, "0"]]}
POINTER = "version https://git-lfs.github.com/spec/v1\noid sha256:" + "0" * 64 + "\nsize 4242424\n"
FAILED = 0


def check(name, condition, detail=""):
    global FAILED
    print("%s  %s%s" % ("PASS" if condition else "FAIL", name, ("   [" + str(detail)[:600] + "]") if detail and not condition else ""))
    sys.stdout.flush()
    FAILED += 0 if condition else 1


def new_home(work, name):
    home = os.path.join(work, name)
    os.makedirs(os.path.join(home, "Library", "Wolfram", "Kernel"))
    licence = os.path.join(os.path.expanduser("~"), "Library", "Wolfram", "Licensing")
    if os.path.isdir(licence):
        os.symlink(licence, os.path.join(home, "Library", "Wolfram", "Licensing"))
    return home


def copy_core(target):
    for name in CORE_FILES:
        place = os.path.join(target, name)
        os.makedirs(os.path.dirname(place), exist_ok=True)
        shutil.copy2(os.path.join(SOURCE, name), place)
    for name in CORE_DIRECTORIES:
        shutil.copytree(os.path.join(SOURCE, name), os.path.join(target, name),
                        ignore=shutil.ignore_patterns(".DS_Store", "manifest.json", "__pycache__", "_stats.json"))


def package_version():
    text = open(os.path.join(SOURCE, "PacletInfo.wl"), encoding="utf-8").read()
    return text.split('"Version" -> "', 1)[1].split('"', 1)[0]


def add_paclets(home, engine):
    repository = os.path.join(home, "Library", "Wolfram", "Paclets", "Repository")
    version = package_version()
    copy_core(os.path.join(repository, "SubTropica-" + version))
    if not engine:
        return
    addon = os.path.join(repository, "HyperFLINT-" + version)
    os.makedirs(os.path.join(addon, "data"))
    text = open(os.path.join(SOURCE, "paclet-hyperflint", "PacletInfo.wl"), encoding="utf-8").read()
    before, rest = text.split('"Version" -> "', 1)
    with open(os.path.join(addon, "PacletInfo.wl"), "w", encoding="utf-8") as stream:
        stream.write(before + '"Version" -> "' + version + '"' + rest.split('"', 1)[1])
    hyperflint = os.path.join(SOURCE, "HyperFLINT")
    shutil.copy2(os.path.join(hyperflint, "data", "mzv_reductions.json"), os.path.join(addon, "data"))
    for name in ("LICENSE", "THIRD-PARTY-LICENSES"):
        shutil.copy2(os.path.join(hyperflint, name), addon)
    shutil.copytree(os.path.join(hyperflint, "dist"), os.path.join(addon, "dist"), ignore=shutil.ignore_patterns(".DS_Store"))


def command(home, arguments, root=None, text=None, seconds=900):
    """One call of the plugin's command with a small environment: (exit code, answer)."""
    env = {"HOME": home, "WOLFRAM_USERBASE": os.path.join(home, "Library", "Wolfram"), "PATH": "/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "en_US.UTF-8",
           "USER": os.environ.get("USER", ""), "SUBTROPICA_ALLOW_UNSAFE_LOCATIONS": "1",
           "SUBTROPICA_MAX_KERNELS": os.environ.get("SUBTROPICA_MAX_KERNELS", "4")}
    if root:
        env["SUBTROPICA_ROOT"] = root
    done = subprocess.run([PYTHON, "-I", os.path.join(SCRIPTS, "subtropica.py")] + arguments, input=text, env=env, cwd=home,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=seconds)
    try:
        return done.returncode, json.loads(done.stdout)
    except ValueError:
        return done.returncode, {"unreadable": done.stdout[-300:] + done.stderr[-300:]}


def engine_path(report):
    """The path of the engine that the package would call, as it reports it itself."""
    kernel = report.get("kernel") if isinstance(report.get("kernel"), dict) else {}
    versions = kernel.get("versions") if isinstance(kernel.get("versions"), dict) else {}
    return str(versions.get("HyperFlintPath", "")).strip('"')


def describe(case, home, report):
    kernel = report.get("kernel") if isinstance(report.get("kernel"), dict) else {}
    print("      python %s, package %s, integrator %s, engine %s" % (
        report.get("python"), kernel.get("version"), kernel.get("integrator"), engine_path(report)[-110:] or "none"))
    print("      versions: %s" % (kernel.get("versions"),))
    print("      problems: %s" % (report.get("problems") or "none"))
    if kernel:
        have = os.path.realpath(str(kernel.get("user_directory", "")))
        check(case + ": the kernel works in the separate user directory", have == os.path.realpath(os.path.join(home, "Library", "Wolfram")), have)


def box(case, home, root=None):
    """The massless box through the command; reference: the closed form at s = -1, t = -3/7."""
    if os.environ.get("ST_TEST_DOCTOR_ONLY"):
        return
    code, record = command(home, ["integrate", "-", "--wait", "600"], root, json.dumps(BOX))
    check(case + ": the box integrates", record.get("state") == "done", record)
    if record.get("state") != "done":
        return
    code, value = command(home, ["evaluate", record["job"], "s12=-1", "s23=-3/7"], root)
    log = math.log(3.0 / 7.0)
    want = {-2: 4 * 7.0 / 3, -1: -2 * log * 7.0 / 3, 0: -4 * math.pi ** 2 / 3 * 7.0 / 3}
    have = {row["eps_power"]: float(row["re"]) for row in value.get("coefficients", [])}
    check(case + ": its series agrees with the closed form to 1e-8",
          all(abs(have.get(k, 1e99) - v) <= 1e-8 * (1 + abs(v)) for k, v in want.items()), value)


def case_paclets(work):
    home = new_home(work, "paclets")
    add_paclets(home, engine=True)
    code, report = command(home, ["doctor"])
    describe("paclets", home, report)
    origin = {row["setting"]: row["origin"] for row in report.get("settings", [])}
    check("paclets: doctor finds the package without a setting, and all is in order",
          code == 0 and report.get("ok") is True and origin.get("SUBTROPICA_ROOT") == "found", report.get("problems"))
    check("paclets: the engine is that of the add-on", os.path.join("Repository", "HyperFLINT-") in engine_path(report), report.get("kernel"))
    box("paclets", home)


def case_core(work):
    home = new_home(work, "core")
    add_paclets(home, engine=False)
    code, report = command(home, ["doctor"])
    describe("core", home, report)
    check("core: doctor succeeds and warns that the engine is not installed",
          report.get("ok") is True and any("HyperFLINT is not installed" in text for text in report.get("warnings", [])), report)
    box("core", home)


def case_checkout(work):
    home = new_home(work, "checkout")
    code, report = command(home, ["doctor"], SOURCE)
    describe("checkout", home, report)
    check("checkout: doctor finds all in order", code == 0 and report.get("ok") is True, report.get("problems"))
    box("checkout", home, SOURCE)


def case_pointer(work):
    home = new_home(work, "pointer")
    root = os.path.join(work, "pointer-tree")
    copy_core(root)
    shutil.copytree(os.path.join(SOURCE, "HyperFLINT", "dist"), os.path.join(root, "HyperFLINT", "dist"))
    for directory, _, names in os.walk(os.path.join(root, "HyperFLINT", "dist")):
        for name in names:
            if name != "VERSION":
                with open(os.path.join(directory, name), "w", encoding="utf-8") as stream:
                    stream.write(POINTER)
    code, report = command(home, ["doctor"], root)
    describe("pointer", home, report)
    check("pointer: doctor names the Git LFS pointer", code != 0 and any("LFS pointer" in problem for problem in report.get("problems", [])), report)


def case_other(work):
    engine = os.environ.get("ST_TEST_OLD_ENGINE", "")
    if not os.path.isfile(engine):
        print("SKIP  other: ST_TEST_OLD_ENGINE does not name a file")
        return
    home = new_home(work, "other")
    add_paclets(home, engine=True)
    with open(os.path.join(home, "Library", "Wolfram", "Kernel", "SubTropicaConfig.m"), "w", encoding="utf-8") as stream:
        stream.write('<|"HyperFlintPath" -> "%s"|>\n' % engine)
    code, report = command(home, ["doctor"])
    describe("other", home, report)
    # the package replaces a saved engine of another version by its own (SubTropica, 2026-12-29)
    check("other: the package does not use the saved engine of another version",
          os.path.realpath(engine_path(report)) != os.path.realpath(engine), engine_path(report))
    check("other: doctor has no complaint", report.get("ok") is True, report)
    if report.get("ok"):
        box("other", home)


CASES = {"paclets": case_paclets, "core": case_core, "checkout": case_checkout, "pointer": case_pointer, "other": case_other}


def main(argv):
    if not os.path.isfile(os.path.join(SOURCE, "SubTropica.wl")):
        print("set SUBTROPICA_SOURCE to a checkout of SubTropica with the engine's binaries")
        return 2
    unknown = [name for name in argv if name not in CASES]
    if unknown:
        print("unknown cases: %s" % ", ".join(unknown))
        return 2
    work = os.path.realpath(tempfile.mkdtemp(prefix="subtropica-installations-", dir=os.environ.get("ST_TEST_WORK")))
    try:
        for name in argv or list(CASES):
            CASES[name](work)
    finally:
        shutil.rmtree(work, ignore_errors=True)   # rmtree removes a link itself, never what it points to
    print("failed checks: %d" % FAILED)
    return FAILED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
