#!/usr/bin/env python3
"""Batch entry point of the SubTropica agent plugin.

Every operation prints one JSON object on standard output.  The exit code is 0 on success,
1 for a refused request, and 2 for a wrong command line.

    subtropica.py doctor
    subtropica.py integrate REQUEST.json        (or - for standard input)  [--wait SECONDS]
    subtropica.py status JOB
    subtropica.py result JOB [--max-chars N]
    subtropica.py cancel JOB
    subtropica.py evaluate JOB NAME=VALUE [NAME=VALUE ...]     (quote an indexed name: 'MM[1]=-1')
    subtropica.py jobs [--remove JOB]
    subtropica.py library search [TEXT] [--nickel N] [--loops L] [--legs N] [--mass-scales K]
                                 [--function-class C] [--has-result] [--graph REQUEST.json] [--limit N]
    subtropica.py library get CNI [--expression] [--max-chars N]

Settings come from environment variables (SUBTROPICA_ROOT, SUBTROPICA_WOLFRAMSCRIPT,
SUBTROPICA_MAX_KERNELS, SUBTROPICA_TIME_LIMIT, SUBTROPICA_MEMORY_LIMIT_GB,
SUBTROPICA_MIN_FREE_DISK_GB); `doctor` shows the values in effect.

Python 3.9 or later, standard library only.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from st_agent import api, jobs  # noqa: E402
from st_agent.errors import RequestError  # noqa: E402
from st_agent.request import loads  # noqa: E402
from st_agent.settings import Settings  # noqa: E402


def _read_request(path: str):
    text = sys.stdin.read() if path == "-" else open(path, "r", encoding="utf-8").read()
    return loads(text)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="subtropica.py", description="Run SubTropica in batch mode and query its library.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="check the installation")
    integrate = commands.add_parser("integrate", help="start an integration job")
    integrate.add_argument("request", help="a JSON file with the request, or - for standard input")
    integrate.add_argument("--wait", type=float, default=0.0, help="wait up to this many seconds for the job to end")
    for name in ("status", "cancel"):
        commands.add_parser(name, help="%s of a job" % name).add_argument("job")
    result = commands.add_parser("result", help="the result of a finished job")
    result.add_argument("job")
    result.add_argument("--max-chars", type=int, default=jobs.DEFAULT_RESULT_CHARS)
    evaluate = commands.add_parser("evaluate", help="evaluate the result of a job at a Euclidean point")
    evaluate.add_argument("job")
    evaluate.add_argument("point", nargs="+", metavar="NAME=VALUE", help="for example s12=-1 s23=-3/7")
    listing = commands.add_parser("jobs", help="list the jobs, or remove a finished one")
    listing.add_argument("--remove", metavar="JOB")
    library = commands.add_parser("library", help="query the library of known integrals")
    actions = library.add_subparsers(dest="action", required=True)
    search = actions.add_parser("search")
    search.add_argument("text", nargs="?")
    search.add_argument("--nickel")
    search.add_argument("--loops", type=int)
    search.add_argument("--legs", type=int)
    search.add_argument("--mass-scales", type=int)
    search.add_argument("--function-class")
    search.add_argument("--has-result", action="store_true")
    search.add_argument("--graph", metavar="REQUEST.json", help="a JSON file with edges and nodes")
    search.add_argument("--limit", type=int, default=20)
    get = actions.add_parser("get")
    get.add_argument("cni")
    get.add_argument("--expression", action="store_true", help="also read the stored expression (one kernel call)")
    get.add_argument("--max-chars", type=int, default=6000)
    return parser


def main(argv=None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "doctor":
            out = api.doctor()
        elif arguments.command == "integrate":
            out = api.integrate(_read_request(arguments.request))
            if arguments.wait > 0 and out.get("state") in ("running", "starting"):
                out = dict(out, **jobs.wait(Settings(), out["job"], arguments.wait))
        elif arguments.command == "status":
            out = api.status(arguments.job)
        elif arguments.command == "cancel":
            out = api.cancel(arguments.job)
        elif arguments.command == "result":
            out = api.result(arguments.job, arguments.max_chars)
        elif arguments.command == "evaluate":
            point = {}
            for item in arguments.point:
                name, separator, value = item.partition("=")
                if not separator or not name:
                    raise RequestError("bad_point", "a point is given as NAME=VALUE, for example s12=-1")
                point[name] = value
            out = api.evaluate(arguments.job, point)
        elif arguments.command == "jobs":
            out = api.list_jobs(arguments.remove)
        elif arguments.action == "search":
            filters = {"query": arguments.text, "nickel": arguments.nickel, "loops": arguments.loops, "legs": arguments.legs,
                       "mass_scales": arguments.mass_scales, "function_class": arguments.function_class,
                       "has_result": True if arguments.has_result else None, "limit": arguments.limit}
            if arguments.graph:
                graph = _read_request(arguments.graph)
                filters["edges"], filters["nodes"] = graph.get("edges"), graph.get("nodes")
            out = api.library_search(**filters)
        else:
            out = api.library_get(arguments.cni, expression=arguments.expression, max_chars=arguments.max_chars)
    except RequestError as error:
        print(json.dumps(error.as_dict(), indent=1))
        return 1
    except OSError as error:
        print(json.dumps({"error": "os_error", "message": str(error)[:300]}, indent=1))
        return 1
    print(json.dumps(out, indent=1))
    return 0 if out.get("ok", True) is not False and out.get("state") != "refused" else 1


if __name__ == "__main__":
    sys.exit(main())
