"""Validation of an integration request and its translation for the runner.

The input is the JSON object that an agent sends.  The output is the object that
``runner.wls`` reads: every expression is a syntax tree (see ``parser``), every option has
a checked type, and every name of the user that is not a symbol of the problem has a
generated name ``prm1, prm2, ...``.  Nothing here starts a process.
"""

import json
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from . import parser
from .errors import RequestError

MAX_REQUEST_BYTES = 200000
MAX_EDGES = 64
MAX_LEGS = 16
MAX_VERTEX = 99
MAX_VARIABLES = 32
MAX_SUBSTITUTIONS = 64
ORDER_RANGE = (-12, 8)
CLEAN_OUTPUT_MAX_WEIGHT = 12

#: Names that a user may not give to a parameter: constants and functions of the Wolfram
#: language that a physicist might type, and the symbols that occur in results.
REFUSED_NAMES = frozenset(
    "Pi E I Log Sqrt Exp Gamma EulerGamma Infinity Hlog Mpl mzv zeta delta Wm Wp "
    "ZeroInfPeriod Zeta PolyLog Sin Cos D N C O K "
    # names that a reader of a result would take for a constant or for the regulator
    "Catalan Degree GoldenRatio Glaisher Khinchin True False Null None Indeterminate ComplexInfinity "
    "DirectedInfinity PolyGamma epsilon Epsilon eps".split()
)

_LABEL = re.compile(r"(?:0|(?P<name>[mM])(?:\[(?P<index>[1-9][0-9]?)\])?)")
_SUBSCRIPT = re.compile(r"Subscript\[\s*(?P<name>[mM])\s*,\s*(?P<index>[1-9][0-9]?)\s*\]")
_VARIABLE = re.compile(r"x[0-9]{1,3}")
_MANDELSTAM = re.compile(r"s[1-9]{2,8}")
_CNI = re.compile(r"[0-9A-Za-z|:_]{1,200}")
_GENERATED = re.compile(r"prm[0-9]+")


# ---------------------------------------------------------------------------
# Strict JSON
# ---------------------------------------------------------------------------

def _no_duplicates(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    seen: Dict[str, Any] = {}
    for key, value in pairs:
        if key in seen:
            raise RequestError("duplicate_key", "the key %r occurs twice in the request" % key)
        seen[key] = value
    return seen


def _no_constant(name: str) -> Any:
    raise RequestError("bad_number", "the request contains %s, which is not a number of JSON" % name)


def loads(text: str) -> Any:
    """Read JSON strictly: no duplicate keys, no NaN or Infinity, a size limit."""
    if len(text) > MAX_REQUEST_BYTES:
        raise RequestError("too_long", "the request has more than %d characters" % MAX_REQUEST_BYTES)
    try:
        return json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    except RequestError:
        raise
    except (ValueError, RecursionError) as error:
        raise RequestError("bad_json", "the request is not valid JSON: %s" % str(error)[:120])


def _integer(value: Any, what: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise RequestError("bad_type", "%s must be an integer" % what)
    if not low <= value <= high:
        raise RequestError("out_of_range", "%s must lie between %d and %d" % (what, low, high))
    return value


def _choice(value: Any, what: str, allowed: Tuple[Any, ...]) -> Any:
    """The value if it equals one of the allowed ones in type and value (True is not 1)."""
    for candidate in allowed:
        if type(candidate) is type(value) and candidate == value:
            return value
    raise RequestError("bad_value", "%s must be one of %s" % (what, ", ".join(map(repr, allowed))))


# ---------------------------------------------------------------------------
# Graphs
# ---------------------------------------------------------------------------

def parse_label(value: Any, what: str) -> List[Any]:
    """A mass label: 0, m, M, m[i] or M[i].  Returns ["zero"], ["m"], ["M", 3], ..."""
    if isinstance(value, bool):
        raise RequestError("bad_label", "%s: a mass label is 0, m, M, m[i] or M[i]" % what)
    if isinstance(value, int):
        text = str(value)
    elif isinstance(value, str):
        text = value.strip()
        subscript = _SUBSCRIPT.fullmatch(text)
        if subscript is not None:  # the spelling of a few library entries
            text = "%s[%s]" % (subscript.group("name"), subscript.group("index"))
    else:
        raise RequestError("bad_label", "%s: a mass label is 0, m, M, m[i] or M[i]" % what)
    match = _LABEL.fullmatch(text)
    if match is None:
        raise RequestError(
            "bad_label",
            "%s: the mass label %r is not one of 0, m, M, m[i], M[i] (i from 1 to 99)" % (what, text[:40]),
        )
    if match.group("name") is None:
        return ["zero"]
    if match.group("index") is None:
        return [match.group("name")]
    return [match.group("name"), int(match.group("index"))]


def squared(label: List[Any]) -> Optional[str]:
    """The symbol of the squared mass that the package uses for a label: mm, MM, mm[i], MM[i]."""
    if label[0] == "zero":
        return None
    name = label[0] * 2
    return name if len(label) == 1 else "%s[%d]" % (name, label[1])


def _graph(request: Dict[str, Any]) -> Dict[str, Any]:
    edges_in, nodes_in = request.get("edges"), request.get("nodes")
    if not isinstance(edges_in, list) or not edges_in:
        raise RequestError("bad_graph", "edges must be a non-empty list of [vertex, vertex, mass]")
    if not isinstance(nodes_in, list):
        raise RequestError("bad_graph", "nodes must be a list of [vertex, mass]")
    if len(edges_in) > MAX_EDGES:
        raise RequestError("too_large", "a graph has at most %d edges" % MAX_EDGES)
    if len(nodes_in) > MAX_LEGS:
        raise RequestError("too_large", "a graph has at most %d external legs" % MAX_LEGS)
    edges: List[List[Any]] = []
    vertices: Set[int] = set()
    for position, edge in enumerate(edges_in, 1):
        if not isinstance(edge, list) or len(edge) != 3:
            raise RequestError("bad_graph", "edge %d must be [vertex, vertex, mass]" % position)
        a = _integer(edge[0], "a vertex of edge %d" % position, 1, MAX_VERTEX)
        b = _integer(edge[1], "a vertex of edge %d" % position, 1, MAX_VERTEX)
        edges.append([a, b, parse_label(edge[2], "edge %d" % position)])
        vertices.update((a, b))
    nodes: List[List[Any]] = []
    for position, node in enumerate(nodes_in, 1):
        if not isinstance(node, list) or len(node) != 2:
            raise RequestError("bad_graph", "node %d must be [vertex, mass]" % position)
        vertex = _integer(node[0], "the vertex of node %d" % position, 1, MAX_VERTEX)
        if vertex not in vertices:
            raise RequestError("bad_graph", "node %d sits on vertex %d, which no edge touches" % (position, vertex))
        nodes.append([vertex, parse_label(node[1], "node %d" % position)])
    # connectedness, which the loop number below assumes
    reached, frontier = set(), [edges[0][0]]
    while frontier:
        vertex = frontier.pop()
        if vertex in reached:
            continue
        reached.add(vertex)
        frontier.extend(b if a == vertex else a for a, b, _ in edges if vertex in (a, b))
    if reached != vertices:
        raise RequestError("bad_graph", "the graph is not connected")
    loops = len(edges) - len(vertices) + 1
    # momentum conservation, which the package would refuse only after its load
    if len(nodes) == 1 and nodes[0][1] != ["zero"]:
        raise RequestError("bad_graph", "a graph with one external leg needs the mass label 0 on it (its momentum vanishes)")
    if len(nodes) == 2 and nodes[0][1] != nodes[1][1]:
        raise RequestError("bad_graph", "the two legs of a two-point graph carry the same momentum squared: give both the same mass label")
    kinematic = set()
    for item in edges + nodes:
        symbol = squared(item[-1])
        if symbol is not None:
            kinematic.add(symbol)
    return {"edges": edges, "nodes": nodes, "loops": loops, "legs": len(nodes), "masses": sorted(kinematic)}


def _kinematic_symbol(tree: parser.Node, masses: Set[str], legs: int) -> Optional[str]:
    """The name of a kinematic symbol if the tree is one, else None.

    Squared masses come from the labels of the graph.  A Mandelstam invariant is ``s``
    followed by increasing leg numbers.  The runner checks the exact set against the
    package, since only the package knows which invariants its basis contains.
    """
    if tree[0] == "idx":
        name = "%s[%d]" % (tree[1], tree[2])
        return name if name in masses else None
    if tree[0] == "sym":
        name = tree[1]
        if name in masses:
            return name
        if _MANDELSTAM.fullmatch(name) is not None:
            digits = [int(ch) for ch in name[1:]]
            if all(a < b for a, b in zip(digits, digits[1:])) and digits[-1] <= legs and legs >= 4:
                return name
    return None


class _Names:
    """The generated names of one request: prm1, prm2, ... for the names of the user."""

    def __init__(self) -> None:
        self.forward: Dict[str, str] = {}

    def of(self, name: str) -> str:
        if name in REFUSED_NAMES:
            raise RequestError(
                "refused_name",
                "the name %r is a constant, a function or a symbol of results and cannot be a parameter" % name,
            )
        if _GENERATED.fullmatch(name) is not None:
            raise RequestError("refused_name", "names of the form prm1, prm2, ... are generated by the plugin")
        if name not in self.forward:
            self.forward[name] = "prm%d" % (len(self.forward) + 1)
        return self.forward[name]

    def backward(self) -> Dict[str, str]:
        return {generated: name for name, generated in self.forward.items()}


def _rename_free(tree: parser.Node, keep: Set[str], generated: _Names, what: str) -> parser.Node:
    """Rename every plain name outside `keep`; refuse an indexed name outside `keep`."""
    kind = tree[0]
    if kind == "sym":
        return tree if tree[1] in keep else ["sym", generated.of(tree[1])]
    if kind == "idx":
        name = "%s[%d]" % (tree[1], tree[2])
        if name not in keep:
            raise RequestError("bad_name", "%s: %s is not a symbol of this problem" % (what, name))
        return tree
    if kind == "int":
        return tree
    if kind in ("add", "mul"):
        return [kind, [_rename_free(child, keep, generated, what) for child in tree[1]]]
    return ["pow", _rename_free(tree[1], keep, generated, what), _rename_free(tree[2], keep, generated, what)]


# ---------------------------------------------------------------------------
# Options
# ---------------------------------------------------------------------------

def _dimension(value: Any) -> parser.Node:
    if not isinstance(value, str):
        raise RequestError("bad_type", "dimension must be a string such as \"4 - 2*eps\"")
    tree = parser.parse(value)
    linear = parser.eps_linear(tree)
    if linear is None or parser.names(tree) - {"eps"}:
        raise RequestError("bad_dimension", "dimension must have the form D0 + c*eps with numbers D0 and c")
    if linear[1] == 0:
        raise RequestError("bad_dimension", "dimension must contain eps (for example 4 - 2*eps)")
    return tree


def _substitutions(value: Any, masses: Set[str], legs: int, generated: _Names) -> List[List[Any]]:
    if not isinstance(value, dict):
        raise RequestError("bad_type", "substitutions must be an object such as {\"s12\": \"-1\"}")
    if len(value) > MAX_SUBSTITUTIONS:
        raise RequestError("too_large", "at most %d substitutions" % MAX_SUBSTITUTIONS)
    parsed: List[Tuple[str, parser.Node, parser.Node]] = []
    for left, right in value.items():
        left_tree = parser.parse(left)
        symbol = _kinematic_symbol(left_tree, masses, legs)
        if symbol is None:
            raise RequestError(
                "bad_substitution",
                "the left side %r is not a kinematic symbol of this graph (squared masses %s, and "
                "Mandelstam invariants such as s12 for four or more legs)" % (left[:40], ", ".join(sorted(masses)) or "none"),
            )
        if isinstance(right, bool) or not isinstance(right, (str, int)):
            raise RequestError("bad_type", "the right side of %s must be a string or an integer" % symbol)
        parsed.append((symbol, left_tree, parser.parse(str(right))))
    substituted = {symbol for symbol, _, _ in parsed}
    if len(substituted) != len(parsed):
        raise RequestError("bad_substitution", "a symbol is substituted twice")
    result = []
    for symbol, left_tree, right_tree in parsed:
        used = parser.names(right_tree)
        if "eps" in used:
            raise RequestError("bad_substitution", "the right side of %s contains eps, the regulator, which cannot be a kinematic value" % symbol)
        feynman = sorted(name for name in used if _VARIABLE.fullmatch(name) is not None)
        if feynman:
            raise RequestError(
                "bad_substitution",
                "the right side of %s contains %s, which is the name of a Feynman parameter of the package; use another name"
                % (symbol, ", ".join(feynman)),
            )
        clash = used & substituted
        if clash:
            raise RequestError(
                "bad_substitution",
                "the right side of %s contains %s, which is itself substituted" % (symbol, ", ".join(sorted(clash))),
            )
        keep = {name for name in parser.names(right_tree) if _kinematic_symbol(_as_tree(name), masses, legs)}
        result.append([left_tree, _rename_free(right_tree, keep, generated, "the right side of %s" % symbol)])
    return result


def _as_tree(name: str) -> parser.Node:
    match = re.fullmatch(r"([A-Za-z][A-Za-z0-9]*)\[([0-9]+)\]", name)
    return ["idx", match.group(1), int(match.group(2))] if match else ["sym", name]


def _options(request: Dict[str, Any], masses: Set[str], legs: int, generated: _Names, limits: Dict[str, int]) -> Dict[str, Any]:
    options: Dict[str, Any] = {"Order": 0}
    if "order" in request:
        options["Order"] = _integer(request["order"], "order", *ORDER_RANGE)
    if "dimension" in request:
        options["Dimension"] = _dimension(request["dimension"])
    if "substitutions" in request:
        options["Substitutions"] = _substitutions(request["substitutions"], masses, legs, generated)
    if "subtraction" in request:
        options["Subtraction"] = _choice(request["subtraction"], "subtraction", ("Automatic", "Damped", "Undamped"))
    if "integrator" in request:
        options["Integrator"] = _choice(request["integrator"], "integrator", ("Automatic", "HyperFLINT", "HyperIntica"))
    if "find_roots" in request:
        options["FindRoots"] = _choice(request["find_roots"], "find_roots", (True, False, "Automatic"))
    if "time_budget" in request:
        options["TimeBudget"] = _integer(request["time_budget"], "time_budget", 1, limits["time_limit"])
    if "memory_budget" in request:
        options["MemoryBudget"] = _integer(request["memory_budget"], "memory_budget", 256, limits["memory_limit_gb"] * 1024)
    return options


_KEYS_COMMON = {"form", "order", "dimension", "subtraction", "integrator", "find_roots", "time_budget", "memory_budget", "label"}
_KEYS = {
    "graph": _KEYS_COMMON | {"edges", "nodes", "substitutions"},
    "cni": _KEYS_COMMON | {"cni", "substitutions"},
    "euler": _KEYS_COMMON | {"integrand", "variables"},
}


def normalize(request: Any, limits: Dict[str, int], library_graph: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Check an integration request and translate it for the runner.

    Parameters
    ----------
    request : dict
        The request of the agent, already read by ``loads``.
    limits : dict
        ``kernels``, ``time_limit`` (seconds) and ``memory_limit_gb`` of the settings.
    library_graph : dict, optional
        For the form ``"cni"``: ``{"edges": ..., "nodes": ...}`` of the library entry, which
        the caller looked up.  The graph then passes the same checks as a user's graph.

    Returns
    -------
    dict
        The request for ``runner.wls``.

    Raises
    ------
    RequestError
        With the reason of the refusal.
    """
    if not isinstance(request, dict):
        raise RequestError("bad_type", "a request must be a JSON object")
    form = request.get("form")
    if form not in _KEYS:
        raise RequestError("bad_form", "form must be \"graph\", \"cni\" or \"euler\"")
    unknown = set(request) - _KEYS[form]
    if unknown:
        raise RequestError("unknown_key", "unknown key(s) for the form %s: %s" % (form, ", ".join(sorted(unknown))))
    generated = _Names()
    out: Dict[str, Any] = {"op": "integrate", "form": form, "kernels": limits["kernels"]}
    if "label" in request:
        if not isinstance(request["label"], str) or re.fullmatch(r"[A-Za-z0-9 _.,:^()/+=-]{0,80}", request["label"]) is None:
            raise RequestError("bad_label", "label must be at most 80 letters, digits, spaces or _ . , : ^ ( ) / + = -")
        out["label"] = request["label"]

    if form in ("graph", "cni"):
        if form == "cni":
            cni = request.get("cni")
            if not isinstance(cni, str) or _CNI.fullmatch(cni) is None:
                raise RequestError("bad_cni", "cni must be a CNickelIndex of the library, such as \"e12|e3|e3|e|:000|00|00|0|\"")
            if library_graph is None:
                raise RequestError("unknown_cni", "the library has no entry %s" % cni)
            graph = _graph({"edges": library_graph.get("edges"), "nodes": library_graph.get("nodes")})
            out["cni"] = cni
        else:
            graph = _graph(request)
        masses = set(graph["masses"])
        out.update(edges=graph["edges"], nodes=graph["nodes"], loops=graph["loops"], legs=graph["legs"])
        out["options"] = _options(request, masses, graph["legs"], generated, limits)
        out["kinematic_masses"] = graph["masses"]
        weight = 2 * graph["loops"] + out["options"]["Order"]
    else:
        variables = request.get("variables")
        if not isinstance(variables, list) or not variables or len(variables) > MAX_VARIABLES:
            raise RequestError("bad_variables", "variables must be a list of 1 to %d names x1, x2, ..." % MAX_VARIABLES)
        for variable in variables:
            if not isinstance(variable, str) or _VARIABLE.fullmatch(variable) is None:
                raise RequestError("bad_variables", "an integration variable must be named x1, x2, ... (found %r)" % (str(variable)[:20],))
        if len(set(variables)) != len(variables):
            raise RequestError("bad_variables", "an integration variable occurs twice")
        if not isinstance(request.get("integrand"), str):
            raise RequestError("bad_type", "integrand must be a string")
        tree = parser.parse(request["integrand"])
        used = parser.names(tree)
        for name in sorted(used):
            if "[" in name:
                raise RequestError("bad_name", "an Euler integrand has no indexed names (found %s)" % name)
            if _VARIABLE.fullmatch(name) is not None and name not in variables:
                raise RequestError("bad_variables", "%s occurs in the integrand and is not among the variables" % name)
        missing = [variable for variable in variables if variable not in used]
        if missing:
            raise RequestError("bad_variables", "the integrand does not contain %s" % ", ".join(missing))
        keep = set(variables) | {"eps"}
        out["integrand"] = _rename_free(tree, keep, generated, "the integrand")
        out["variables"] = list(variables)
        out["options"] = _options(request, set(), 0, generated, limits)
        weight = len(variables) + out["options"]["Order"]

    out["names"] = generated.backward()
    out["clean_output"] = weight <= CLEAN_OUTPUT_MAX_WEIGHT
    return out
