"""The operations of the plugin, shared by the command and the MCP server.

Each function takes plain JSON-compatible arguments and returns a JSON-compatible dict.  A
refusal is a ``RequestError``; the callers turn it into their own error form.
"""

import os
import re
import sys
import tempfile
from fractions import Fraction
from typing import Any, Dict, List, Optional

from . import __version__, SUPPORTED, jobs, parser, request as request_module
from .errors import RequestError
from .settings import Settings
from .store import clean_text, ensure_home, job_dir, read_json, read_tail, read_text

_RATIONAL = re.compile(r"-?[0-9]{1,40}(?:/[0-9]{1,40})?")
_POINT_NAME = re.compile(r"(?:mm|MM)(?:\[[1-9][0-9]?\])?|s[1-9]{2,8}")
SHORT_WAIT = 200.0   # a short call waits up to 60 s for its lock and runs up to 120 s
_SETTINGS: Optional[Settings] = None


def _settings() -> Settings:
    """The settings, resolved once for each process.

    A server keeps the program paths that it found at its first call, so that a later
    change of a directory on the PATH cannot put another program in their place.
    """
    global _SETTINGS
    if _SETTINGS is None:
        _SETTINGS = Settings()
    ensure_home(_SETTINGS.home)
    return _SETTINGS


def _require_plain_path(settings: Settings) -> None:
    if " " in settings.home:
        raise RequestError(
            "path_with_space",
            "the jobs directory %r contains a space, which the package's call of polymake does not quote; "
            "set SUBTROPICA_AGENT_HOME to a path without spaces" % settings.home,
        )


def _short(settings: Settings, request: Dict[str, Any]) -> Dict[str, Any]:
    """Run a short call (doctor, evaluate, a stored expression) under a supervisor and wait."""
    record = jobs.start(request, settings)
    job_id = record["job"]
    if record.get("state") == "refused":
        return {"ok": False, "state": "refused", "reason": "another short call (doctor, evaluate, a stored expression) is running; try again"}
    final = jobs.wait(settings, job_id, SHORT_WAIT)
    if final.get("state") not in jobs.FINAL:
        jobs.cancel(settings, job_id)  # do not leave a short call running behind its caller
        final = jobs.wait(settings, job_id, 30.0)
    directory = job_dir(settings.home, job_id)
    result = read_json(os.path.join(directory, "result.json"))
    out: Dict[str, Any] = {"state": final.get("state"), "job": job_id}
    if isinstance(result, dict):
        out.update(result)
    if final.get("state") != "done":
        out["ok"] = False
        out.setdefault("reason", final.get("reason", ""))
        tail = read_tail(os.path.join(directory, "run.log"), 800)
        if tail:
            out["log_tail"] = clean_text(tail.replace("\n", " | "), 800)
    return out


def doctor() -> Dict[str, Any]:
    """Check the installation: settings, Python, wolframscript, the package, its tools."""
    report: Dict[str, Any] = {"plugin_version": __version__, "supported_package_versions": SUPPORTED,
                              "python": sys.version.split()[0], "problems": []}
    try:
        settings = _settings()
    except RequestError as error:
        report["problems"].append(error.message)
        report["ok"] = False
        return report
    report["settings"] = settings.describe()
    problems: List[str] = report["problems"]
    if sys.version_info < (3, 9):
        problems.append("Python 3.9 or later is needed")
    if settings.wolframscript is None:
        problems.append("wolframscript was not found: set SUBTROPICA_WOLFRAMSCRIPT to its absolute path")
    if settings.root is None:
        problems.append("SubTropica was not found: install the paclet, or set SUBTROPICA_ROOT to a checkout")
    if " " in settings.home:
        problems.append("the jobs directory contains a space: set SUBTROPICA_AGENT_HOME to a path without spaces")
    unsafe = settings.unsafe_locations()
    if unsafe and not settings.allow_unsafe:
        problems.extend(unsafe)
        problems.append("jobs are refused until these lie elsewhere, or SUBTROPICA_ALLOW_UNSAFE_LOCATIONS=1 is set in the environment of the server")
    report["warnings"] = list(unsafe) if settings.allow_unsafe else []
    if sys.prefix != getattr(sys, "base_prefix", sys.prefix):
        report["warnings"].append("this process runs with the Python of a virtual environment (%s): whoever can write there chooses the code "
                                  "of the server; start it with the system's python3" % sys.prefix)
    try:
        descriptor, probe = tempfile.mkstemp(prefix=".write-test-", dir=os.path.join(settings.home, "jobs"))
        os.close(descriptor)
        os.unlink(probe)
    except OSError as error:
        problems.append("the jobs directory is not writable (a sandbox?): %s" % str(error)[:120])
    if settings.root:
        entries = os.path.join(settings.root, "library-bundled")
        report["library_present"] = os.path.isdir(entries)
        if not report["library_present"]:
            problems.append("the package directory has no library-bundled/: run STSyncLibrary[] in Mathematica, or use a release paclet")
    if settings.wolframscript and settings.root and not problems:
        kernel = _short(settings, {"op": "doctor"})
        report["kernel"] = kernel
        if not kernel.get("ok"):
            problems.append("the check in a kernel failed: %s" % kernel.get("reason", kernel.get("state")))
        else:
            versions = kernel.get("versions", {})
            pointer = "LFS pointer" in str(kernel.get("hyperflint_binary", ""))
            if isinstance(versions, dict) and versions.get("LibraryVersionMatch") == "False" and not pointer:
                if str(versions.get("HyperFlintPath", "")).strip('"') == "":
                    report["warnings"].append("the engine HyperFLINT is not installed: the slower integrator HyperIntica is used; "
                                              "the paclet HyperFLINT of the release adds it")
                elif versions.get("AllowCLI") == "True":
                    pass    # no library for this platform (Intel Macs): the package calls the program of its own version
                elif "NotLoaded" in str(versions.get("LoadedLibraryVersion", "")):
                    problems.append("the HyperFLINT library does not load; see INSTALL in the package")
                else:
                    problems.append("the HyperFLINT library in use has another version than the package; see INSTALL in the package")
            if pointer:
                problems.append(str(kernel["hyperflint_binary"]))
            elif isinstance(versions, dict):
                # the engine that the package calls from the command line; a saved configuration
                # can name one of another version, and the library's version says nothing about it
                engine = re.fullmatch(r'"?([0-9]+(?:\.[0-9]+)*)"?', str(versions.get("CLIVersion", "")))
                package = re.fullmatch(r'"?([0-9]+(?:\.[0-9]+)*)"?', str(versions.get("SubTropicaVersion", "")))
                if engine and package and engine.group(1) != package.group(1):
                    problems.append("the HyperFLINT program at %s has version %s and the package %s: set HyperFlintPath with ConfigureSubTropica, or remove it"
                                    % (clean_text(str(versions.get("HyperFlintPath", "")).strip('"'), 200), engine.group(1), package.group(1)))
            dependencies = kernel.get("dependencies", {})
            if isinstance(dependencies, dict):
                for name, text in sorted(dependencies.items()):
                    if "(required)" in str(text) and not str(text).startswith("ok"):
                        problems.append("the required tool %s is missing or not working: %s" % (name, clean_text(text, 120)))
                if "ginsh" in dependencies and not str(dependencies["ginsh"]).startswith("ok"):
                    problems.append("ginsh is missing: evaluate needs it (GiNaC; with Homebrew: brew install ginac)")
    report["ok"] = not problems
    return report


def integrate(request: Any) -> Dict[str, Any]:
    """Validate a request and start its job.  Returns the state after at most five seconds."""
    settings = _settings()
    _require_plain_path(settings)
    library_graph = None
    if isinstance(request, dict) and request.get("form") == "cni" and isinstance(request.get("cni"), str):
        from . import library
        if settings.root is None:
            raise RequestError("no_package", "SubTropica was not found; set SUBTROPICA_ROOT")
        index = library.load_index(settings.root, settings.home)
        try:
            library_graph = library.graph_of(index, request["cni"])
        except RequestError as error:
            if error.code != "unknown_cni":
                raise
    normalized = request_module.normalize(request, settings.limits(), library_graph)
    jobs.clear_lost_jobs(settings)
    record = jobs.start(normalized, settings)
    out = {"job": record.get("job"), "state": record.get("state")}
    if record.get("state") == "refused":
        out["reason"] = record.get("reason")
        out["running_job"] = record.get("running_job")
    if normalized.get("names"):
        out["note"] = "names of the request were renamed inside the package: %s" % ", ".join(
            "%s is %s" % (generated, name) for generated, name in sorted(normalized["names"].items()))
    return out


def status(job_id: Any) -> Dict[str, Any]:
    return jobs.status(_settings(), job_id)


def result(job_id: Any, max_chars: int = jobs.DEFAULT_RESULT_CHARS) -> Dict[str, Any]:
    if isinstance(max_chars, bool) or not isinstance(max_chars, int):
        raise RequestError("bad_type", "max_chars must be an integer")
    return jobs.result(_settings(), job_id, max_chars)


def cancel(job_id: Any) -> Dict[str, Any]:
    return jobs.cancel(_settings(), job_id)


def list_jobs(remove: Optional[Any] = None) -> Dict[str, Any]:
    settings = _settings()
    if remove is not None:
        return jobs.remove(settings, remove)
    return {"jobs": jobs.listing(settings), "directory": os.path.join(settings.home, "jobs")}


def evaluate(job_id: Any, point: Any) -> Dict[str, Any]:
    """The coefficients of the series of a finished job at a kinematic point.

    Parameters
    ----------
    job_id : str
        A job that ended ``done``.
    point : dict
        One rational number, as a string such as ``"-3/7"`` or an integer, for each free
        symbol of the result: the kinematic symbols (``s12``, ``mm``, ``MM[1]``) and the
        names that the request used for its parameters.
    """
    settings = _settings()
    directory = job_dir(settings.home, job_id)
    record = jobs.status(settings, job_id)
    if record.get("state") != "done" or record.get("op") != "integrate":
        raise RequestError("no_result", "job %s is not a finished integration" % job_id)
    summary = read_json(os.path.join(directory, "result.json"))
    names = summary.get("names", {}) if isinstance(summary, dict) else {}
    generated = {name: key for key, name in names.items()} if isinstance(names, dict) else {}
    if not isinstance(point, dict) or not point or len(point) > 64:
        raise RequestError("bad_point", "point must be an object such as {\"s12\": \"-1\", \"s23\": \"-3/7\"}")
    pairs = []
    for name, value in point.items():
        if not isinstance(name, str):
            raise RequestError("bad_point", "the names of a point must be strings")
        if isinstance(value, bool) or not isinstance(value, (str, int)):
            raise RequestError("bad_point", "the value of %s must be a rational number as a string, or an integer" % name[:40])
        text = str(value).replace(" ", "")
        if _RATIONAL.fullmatch(text) is None:
            raise RequestError("bad_point", "the value of %s must be a rational number such as -3/7" % name[:40])
        try:
            Fraction(text)
        except ZeroDivisionError:
            raise RequestError("bad_point", "the value of %s divides by zero" % name[:40])
        if name in generated:
            left = ["sym", generated[name]]
        elif isinstance(name, str) and _POINT_NAME.fullmatch(name) is not None:
            left = parser.parse(name)
        else:
            raise RequestError("bad_point", "%s is not a symbol of the result" % str(name)[:40])
        right = parser.parse(("(%s)" % text) if text.startswith("-") else text)
        pairs.append([left, right])
    return _short(settings, {"op": "evaluate", "source_dir": directory, "point": pairs})


def library_search(**filters: Any) -> Dict[str, Any]:
    from . import library
    settings = _settings()
    if settings.root is None:
        raise RequestError("no_package", "SubTropica was not found; set SUBTROPICA_ROOT")
    return library.search(library.load_index(settings.root, settings.home), **filters)


def library_get(cni: Any, expression: bool = False, max_chars: int = 6000) -> Dict[str, Any]:
    from . import library
    settings = _settings()
    if settings.root is None:
        raise RequestError("no_package", "SubTropica was not found; set SUBTROPICA_ROOT")
    if not isinstance(cni, str):
        raise RequestError("bad_cni", "cni must be a string")
    index = library.load_index(settings.root, settings.home)
    entry = library.get(index, settings.root, cni, max_chars=max_chars)
    if expression:
        topology, configuration, result_ids = library.address_of(index, cni)
        if not result_ids:
            entry["expression_note"] = "the entry has no stored expression"
        else:
            stored = _short(settings, {"op": "library_expression", "topology": topology, "configuration": configuration,
                                       "record": result_ids[0]})
            if stored.get("ok"):
                path = os.path.join(job_dir(settings.home, stored["job"]), "result.m")
                text = read_text(path, max_chars + 1) or ""
                entry["expression"] = text[:max_chars]
                entry["expression_file"] = path
                entry["expression_truncated"] = len(text) > max_chars
            else:
                entry["expression_note"] = stored.get("reason", "the stored expression could not be read")
    return entry
