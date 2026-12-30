"""The library of known integrals: a compact index, searches, and the canonical index of a graph.

The package keeps one directory for each mass configuration of each graph,
``<root>/library-bundled/<topology>/<configuration>/``, with ``entry.json`` (the graph,
names, literature records, records of results) and, where results are stored,
``results.json`` (the expressions and their TeX).  This module reads these files as JSON.
No kernel starts, and the Wolfram list text of a stored graph passes a strict tokenizer,
never an evaluator.  Names, descriptions, references and TeX come from submissions: the
functions return them as plain data, cut to fixed lengths, and never interpret them.

The key of an entry is its CNickelIndex, for example ``e12|e3|e3|e|:000|00|00|1|``: a
Nickel index of the graph, a colon, and the colours of the masses in the same order.
``canonical_index`` computes this key for any graph, so that a search by graph finds an
entry whatever the numbering of the vertices and the names of the masses.
"""

import hashlib
import itertools
import json
import math
import os
import re
import stat
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

from . import store
from .errors import RequestError

INDEX_FORMAT = 1                  # raise it when the layout of the index changes
CACHE_NAME = "library-index.json"
LIBRARY_DIR = "library-bundled"
MAX_FILE_BYTES = 4 * 1024 * 1024    # an entry.json or results.json beyond this size is not read
MAX_CACHE_BYTES = 64 * 1024 * 1024  # nor a cache of the index beyond this size
MAX_DIGITS = 20                     # an integer with more digits in such a file reads as None

MAX_GRAPH_TEXT = 20000    # characters of the stored text of edges or of nodes
MAX_GRAPH_EDGES = 200     # edges of a graph
MAX_GRAPH_LEGS = 100      # external legs of a graph
MAX_VERTEX = 9999         # largest vertex number
MAX_NAME = 32             # letters of the name in a mass label
MAX_STEP_LABELS = 1000000     # labels of all the vertex labellings that one step of the canonical search may hold
MAX_SEARCH_LABELS = 10000000  # labels of all the vertex labellings that the canonical search may try
MAX_COLOUR_TOKENS = 5000000   # tokens of all the colour strings that the canonical search may compare

MAX_NAMES = 10            # names of an entry in the index
NAME_CHARS = 80
MAX_REFERENCES = 8        # references of an entry in the index
REFERENCE_CHARS = 160
CLASS_CHARS = 120         # characters of a function class
ORDER_CHARS = 40          # characters of an epsilon order
TEXT_CHARS = 8000         # characters of the search text of an entry
MAX_RECORDS = 12          # literature records that `get` returns
DESCRIPTION_CHARS = 300
AUTHORS_CHARS = 120
SHORT_CHARS = 80          # texkey, version, contributor, dimension, epsilon order of a result
NOTE_CHARS = 200          # doi, normalization, substitutions, a closed-form value
MAX_LETTERS = 40          # letters of the alphabet of a result
LETTER_CHARS = 200
MAX_RESULTS = 20          # stored results that `get` returns
DEFAULT_ROWS = 20
MAX_ROWS = 100
MAX_QUERY = 200
MAX_TEX_CHARS = 1000000

_CNI = re.compile(r"[0-9A-Za-z|:_]{1,200}")
_DIRECTORY = re.compile(r"[0-9A-Za-z_]{1,200}")
_RESULT_ID = re.compile(r"[0-9A-Za-z][0-9A-Za-z._-]{0,63}")
_LABEL = re.compile(r"(?P<name>[A-Za-z]{1,%d})(?:\[(?P<index>[0-9]{1,4})\])?" % MAX_NAME)
_SUBSCRIPT = re.compile(r"Subscript\[\s*(?P<name>[A-Za-z]{1,%d})\s*,\s*(?P<index>[0-9]{1,4})\s*\]" % MAX_NAME)
_STANDARD_LABEL = re.compile(r"0|[mM](?:\[[0-9]{1,4}\])?")
_ARXIV_NEW = re.compile(r"arXiv:\s*([0-9]{4}\.[0-9]{4,5})(?![0-9])", re.IGNORECASE)
_ARXIV_OLD = re.compile(
    r"(?<![A-Za-z-])((?:hep-th|hep-ph|hep-lat|hep-ex|math-ph|math|nucl-th|nucl-ex|gr-qc|astro-ph|cond-mat|quant-ph"
    r"|physics|nlin|cs)(?:\.[A-Z]{2})?/[0-9]{7})(?![0-9])"
)

Graph = Dict[str, List[List[Any]]]


# ---------------------------------------------------------------------------
# The stored text of a graph
# ---------------------------------------------------------------------------

_GRAPH_TOKEN = re.compile(r"[ \t\r\n]*(?:(?P<int>[0-9]+)|(?P<name>[A-Za-z]+)|(?P<op>[{},\[\]]))")
_GRAPH_ALLOWED = re.compile(r"[A-Za-z0-9{},\[\] \t\r\n]*")


class _GraphText:
    """One pass over the tokens of the stored text of edges or of nodes.

    Grammar (the Wolfram list text that the package writes)::

        edges := '{' [edge (',' edge)*] '}'        edge := '{' '{' INT ',' INT '}' ',' label '}'
        nodes := '{' [node (',' node)*] '}'        node := '{' INT ',' label '}'
        label := '0' | NAME | NAME '[' INT ']' | 'Subscript' '[' NAME ',' INT ']'

    A NAME is a run of ASCII letters.  Blanks may separate tokens.
    """

    def __init__(self, text: Any, what: str) -> None:
        self.what = what
        self.pos = 0
        if not isinstance(text, str):
            raise self.fail("it is not a string")
        if len(text) > MAX_GRAPH_TEXT:
            raise self.fail("it has more than %d characters" % MAX_GRAPH_TEXT)
        if _GRAPH_ALLOWED.fullmatch(text) is None:
            bad = sorted(set(ch for ch in text if _GRAPH_ALLOWED.fullmatch(ch) is None))
            raise self.fail("it contains %s" % ", ".join(repr(ch) for ch in bad[:8]))
        self.tokens: List[Tuple[str, str]] = []
        pos, end = 0, len(text.rstrip(" \t\r\n"))
        while pos < end:
            match = _GRAPH_TOKEN.match(text, pos)
            if match is None:  # cannot happen after the check of the characters
                raise self.fail("it cannot be read at position %d" % pos)
            kind = match.lastgroup or ""
            self.tokens.append((kind, match.group(kind)))
            pos = match.end()

    def fail(self, reason: str) -> RequestError:
        return RequestError("bad_library_graph", "the stored %s of a library entry cannot be read: %s" % (self.what, reason))

    def peek(self) -> Tuple[str, str]:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else ("end", "")

    def at(self, symbol: str) -> bool:
        return self.peek() == ("op", symbol)

    def expect(self, symbol: str) -> None:
        if not self.at(symbol):
            raise self.fail("%r should stand where %r stands" % (symbol, self.peek()[1][:20] or "the end"))
        self.pos += 1

    def take(self, kind: str, what: str) -> str:
        found, value = self.peek()
        if found != kind:
            raise self.fail("%s should stand where %r stands" % (what, value[:20] or "the end"))
        self.pos += 1
        return value

    def integer(self, what: str) -> int:
        digits = self.take("int", what)
        if len(digits) > 4:
            raise self.fail("%s has more than 4 digits" % what)
        return int(digits)

    def name(self) -> str:
        letters = self.take("name", "a name")
        if len(letters) > MAX_NAME:
            raise self.fail("a name has more than %d letters" % MAX_NAME)
        return letters

    def label(self) -> str:
        kind, value = self.peek()
        if kind == "int":
            if value != "0":
                raise self.fail("the only number that is a mass label is 0, found %s" % value[:20])
            self.pos += 1
            return "0"
        name = self.name()
        if not self.at("["):
            return name
        self.pos += 1
        if name == "Subscript":  # the spelling of a few entries: Subscript[m, 1] is m[1]
            name = self.name()
            self.expect(",")
        index = self.integer("the index of a mass label")
        self.expect("]")
        return "%s[%d]" % (name, index)

    def edge(self) -> List[Any]:
        self.expect("{")
        self.expect("{")
        a = self.integer("a vertex number")
        self.expect(",")
        b = self.integer("a vertex number")
        self.expect("}")
        self.expect(",")
        label = self.label()
        self.expect("}")
        return [a, b, label]

    def node(self) -> List[Any]:
        self.expect("{")
        vertex = self.integer("a vertex number")
        self.expect(",")
        label = self.label()
        self.expect("}")
        return [vertex, label]

    def rows(self, row: Any, limit: int) -> List[List[Any]]:
        out: List[List[Any]] = []
        self.expect("{")
        if not self.at("}"):
            out.append(row())
            while self.at(","):
                self.pos += 1
                out.append(row())
                if len(out) > limit:
                    raise self.fail("it has more than %d items" % limit)
        self.expect("}")
        if self.pos != len(self.tokens):
            raise self.fail("text follows the closing brace")
        return out


def parse_graph_text(edges_text: Any, nodes_text: Any) -> Graph:
    """Read the stored Wolfram list text of the edges and nodes of a library entry.

    The text is tokenized and matched against a fixed grammar: braces, commas, integers
    and mass labels.  Nothing is evaluated.

    Parameters
    ----------
    edges_text : str
        For example ``"{{{1, 2}, 0}, {{1, 3}, 0}, {{2, 4}, 0}, {{3, 4}, m}}"``.
    nodes_text : str
        For example ``"{{1, 0}, {2, 0}, {4, M}, {3, 0}}"``.

    Returns
    -------
    dict
        ``{"edges": [[a, b, label], ...], "nodes": [[v, label], ...]}`` with integer
        vertex numbers and each label as a string: ``"0"``, a name of ASCII letters
        (``"m"``), or a name with one index (``"m[1]"``).  ``Subscript[m, 1]`` becomes
        ``"m[1]"``.

    Raises
    ------
    RequestError
        ``bad_library_graph`` for any other text.
    """
    edges = _GraphText(edges_text, "edges")
    nodes = _GraphText(nodes_text, "nodes")
    return {"edges": edges.rows(edges.edge, MAX_GRAPH_EDGES), "nodes": nodes.rows(nodes.node, MAX_GRAPH_LEGS)}


def is_standard_label(label: Any) -> bool:
    """Whether a mass label is one that an integration request accepts: 0, m, M, m[i], M[i]."""
    return isinstance(label, str) and _STANDARD_LABEL.fullmatch(label) is not None


# ---------------------------------------------------------------------------
# The canonical index of a graph
# ---------------------------------------------------------------------------
#
# The convention is that of computeNickelIndex in SubTropica.wl, which made the keys of
# the library.
#
# 1. The vertices get the labels 0, 1, 2, ...  Stanza v of the bare string is "e" if
#    vertex v has an external leg, then the labels w >= v of its neighbours in ascending
#    order and in decimal, one per edge (a self-loop gives v itself), then "|".
# 2. Several legs on one vertex count as one leg with a mass of its own, since the
#    integrand sees only their total momentum.  If a graph has several legs and all of
#    them sit on one vertex, it counts as a vacuum graph and has no "e".
# 3. The colour string has one token for each "e" and each edge, in the order of the
#    bare string, and the same "|".  Mass label 0 has the token "0".  Every other label
#    has a number, counted from 1 in the order of first appearance in the string.
#    Parallel edges take the order that makes the colour string smallest.
# 4. Of all labellings the index takes the one with the smallest bare string, and among
#    labellings with that bare string the one with the smallest colour string.
# 5. "Smallest" refers to the order of Mathematica's Order for strings, which is not the
#    order of the code points.  It first compares the strings without their "|",
#    character by character, with digits before "e" and a shorter string before its
#    extensions.  Only if these are equal does the place of the "|" count: the string
#    whose "|" comes first is smaller.  On the library of 2026-12-28 this rule
#    reproduces all 1,107 keys.  The second level decides 12 of them (8 topologies),
#    and in each of these one "|" differs.  Two parts of the rule have no witness among
#    the keys and rest on the form of the collation: that the first of several differing
#    "|" decides, and that a string comes before its extensions (which can matter only
#    with labels or colours of two digits).
#
# The search follows canonicalize in ui/nickel.js: label 0 goes to each vertex in turn,
# the vertices are processed in the order of their labels, the neighbours of a vertex
# that have no label yet get the next free labels in every order, and after each stanza
# only the labellings with the smallest string so far survive.  ui/nickel.js itself
# orders legs before digits and compares stanza by stanza, so its minimum is another
# string than the key of the library for most topologies; the comparison here is that
# of the package.  With labels of one digit (up to 10 vertices) the minimum over these
# breadth-first labellings equals the minimum over all labellings, which the package
# enumerates for up to 8 vertices.  Above 8 vertices the package keeps the labelling of
# its input, and the keys of the library are the minimum over the breadth-first
# labellings (seedCanonicalLargePath in scripts/seed_families.wl), as computed here.


def _order_key(text: str) -> Tuple[str, str]:
    """The sort key of a bare string or a colour string in the order of the package.

    The first component is the string without "|".  Code points order its characters as
    the package does: digits before "e".  The second component puts "|" before all other
    characters, so that among equal first components the earlier "|" is smaller.
    """
    return (text.replace("|", ""), text.replace("|", " "))


def _label(value: Any, what: str) -> str:
    """A mass label as a normalized string, or a refusal."""
    if type(value) in (int, float) and value == 0:  # the package takes 0 and 0. as zero
        return "0"
    if not isinstance(value, str):
        raise RequestError("bad_label", "%s: a mass label is 0, m, M, m[i] or M[i]" % what)
    text = value.strip()
    if text == "0":
        return "0"
    match = _SUBSCRIPT.fullmatch(text) or _LABEL.fullmatch(text)
    if match is None:
        raise RequestError("bad_label", "%s: the mass label %r is not 0, a name, or a name with one index such as m[1]" % (what, text[:40]))
    if match.group("index") is None:
        return match.group("name")
    return "%s[%d]" % (match.group("name"), int(match.group("index")))


def _vertex(value: Any, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise RequestError("bad_graph", "%s must be an integer" % what)
    if not 0 <= value <= MAX_VERTEX:
        raise RequestError("bad_graph", "%s must lie between 0 and %d" % (what, MAX_VERTEX))
    return value


def _checked_graph(edges: Any, nodes: Any) -> Tuple[List[Tuple[int, int, str]], List[Tuple[int, str]]]:
    """The edges and nodes of a connected graph with checked types, or a refusal."""
    if not isinstance(edges, (list, tuple)) or not edges:
        raise RequestError("bad_graph", "edges must be a non-empty list of [vertex, vertex, mass]")
    if not isinstance(nodes, (list, tuple)):
        raise RequestError("bad_graph", "nodes must be a list of [vertex, mass] (an empty list for a vacuum graph)")
    if len(edges) > MAX_GRAPH_EDGES:
        raise RequestError("too_large", "a graph has at most %d edges" % MAX_GRAPH_EDGES)
    if len(nodes) > MAX_GRAPH_LEGS:
        raise RequestError("too_large", "a graph has at most %d external legs" % MAX_GRAPH_LEGS)
    edge_list: List[Tuple[int, int, str]] = []
    touched: Dict[int, List[int]] = {}
    for number, edge in enumerate(edges, 1):
        if not isinstance(edge, (list, tuple)) or len(edge) != 3:
            raise RequestError("bad_graph", "edge %d must be [vertex, vertex, mass]" % number)
        a = _vertex(edge[0], "a vertex of edge %d" % number)
        b = _vertex(edge[1], "a vertex of edge %d" % number)
        edge_list.append((a, b, _label(edge[2], "edge %d" % number)))
        touched.setdefault(a, []).append(b)
        touched.setdefault(b, []).append(a)
    node_list: List[Tuple[int, str]] = []
    for number, node in enumerate(nodes, 1):
        if not isinstance(node, (list, tuple)) or len(node) != 2:
            raise RequestError("bad_graph", "node %d must be [vertex, mass]" % number)
        vertex = _vertex(node[0], "the vertex of node %d" % number)
        if vertex not in touched:
            raise RequestError("bad_graph", "node %d sits on vertex %d, which no edge touches" % (number, vertex))
        node_list.append((vertex, _label(node[1], "node %d" % number)))
    reached: Set[int] = set()
    frontier = [edge_list[0][0]]
    while frontier:
        vertex = frontier.pop()
        if vertex not in reached:
            reached.add(vertex)
            frontier.extend(touched[vertex])
    if len(reached) != len(touched):
        raise RequestError("bad_graph", "the graph is not connected")
    return edge_list, node_list


def _arrangements(values: List[int]) -> Iterator[Tuple[int, ...]]:
    """Every distinct order of a list of integers, in lexicographic order (equal integers are not exchanged)."""
    sequence = sorted(values)
    while True:
        yield tuple(sequence)
        i = len(sequence) - 2
        while i >= 0 and sequence[i] >= sequence[i + 1]:
            i -= 1
        if i < 0:
            return
        j = len(sequence) - 1
        while sequence[j] <= sequence[i]:
            j -= 1
        sequence[i], sequence[j] = sequence[j], sequence[i]
        sequence[i + 1:] = reversed(sequence[i + 1:])


_Cells = List[Tuple[Tuple[int, ...], Tuple[int, ...]]]
_UNSEEN, _OPEN = -1, -2  # marks in place of a label: no label yet; one of the labels of a cell


def _fix(labels: List[int], order: List[int], cells: _Cells, vertex: int, label: int) -> Tuple[List[int], List[int], _Cells]:
    """Copies of the labels, of the vertices by label and of the cells, with one vertex of a cell given its label."""
    labels, order = labels[:], order[:]
    labels[vertex], order[label] = label, vertex
    remaining: _Cells = []
    for cell_labels, cell_vertices in cells:
        if vertex in cell_vertices:
            cell_labels = tuple(other for other in cell_labels if other != label)
            cell_vertices = tuple(other for other in cell_vertices if other != vertex)
            if len(cell_vertices) == 1:
                labels[cell_vertices[0]], order[cell_labels[0]] = cell_labels[0], cell_vertices[0]
                continue
        if cell_vertices:
            remaining.append((cell_labels, cell_vertices))
    return labels, order, remaining


def _minimal_labellings(count: int, multiplicity: List[Dict[int, int]], with_leg: Set[int]) -> Tuple[str, List[List[int]]]:
    """The smallest bare string of a graph and every labelling that gives it.

    The labellings are built stanza by stanza.  The neighbours of a vertex that have no
    label yet get the next free labels.  Neighbours that are joined to the vertex by the
    same number of edges form a cell: the stanza is the same for every way to give them
    the labels of the cell, so each of them gets its label only when a later stanza needs
    it.  This lists the same labellings as all orders of the new neighbours would, and
    compares far fewer of them (a vertex with nine new neighbours opens one cell, not 9!
    labellings).

    Parameters
    ----------
    count : int
        Number of vertices; the vertices are 0, ..., count - 1.
    multiplicity : list of dict
        ``multiplicity[u][w]`` is the number of edges between ``u`` and ``w`` (for
        ``w == u`` the number of self-loops).
    with_leg : set of int
        The vertices that carry an external leg.

    Returns
    -------
    tuple
        The bare string and a list of labellings, each as the list of vertices in the
        order of their labels.
    """
    neighbours = [sorted(w for w in row if w != u) for u, row in enumerate(multiplicity)]
    step_limit = MAX_STEP_LABELS // count   # labellings that one step may hold: a bound on memory
    budget = MAX_SEARCH_LABELS // count     # labellings that the search may try: a bound on time
    # a state: the string without "|", the string, the label of each vertex, the vertices by
    # label, the cells (labels, vertices), and the number of vertices that have a label or a cell
    states: List[Tuple[str, str, List[int], List[int], _Cells, int]] = []
    for root in range(count):
        labels, order = [_UNSEEN] * count, [_UNSEEN] * count
        labels[root], order[0] = 0, root
        states.append(("", "", labels, order, [], 1))
    for step in range(count):
        children: List[Tuple[str, str, List[int], List[int], _Cells, int]] = []
        for stream, bare, labels, order, cells, used in states:
            # the vertex of this stanza: known, or any vertex of the cell that holds the label
            settled = [(labels, order, cells)]
            if order[step] < 0:
                candidates = next(cell_vertices for cell_labels, cell_vertices in cells if step in cell_labels)
                settled = [_fix(labels, order, cells, vertex, step) for vertex in candidates]
            for labels, order, cells in settled:
                vertex = order[step]
                # a neighbour in a cell gets each label of the cell in turn
                variants = [(labels, order, cells)]
                for w in neighbours[vertex]:
                    resolved = []
                    for variant in variants:
                        if variant[0][w] != _OPEN:
                            resolved.append(variant)
                            continue
                        open_labels = next(cell_labels for cell_labels, cell_vertices in variant[2] if w in cell_vertices)
                        resolved.extend(_fix(variant[0], variant[1], variant[2], w, label) for label in open_labels)
                        if len(children) + len(resolved) > step_limit:
                            raise _too_symmetric()
                    variants = resolved
                for labels, order, cells in variants:
                    known: List[int] = []
                    for w, times in multiplicity[vertex].items():
                        if labels[w] >= step:  # a later vertex, or the vertex itself for a self-loop
                            known.extend([labels[w]] * times)
                    fresh = [w for w in neighbours[vertex] if labels[w] == _UNSEEN]
                    # the new neighbours take the next labels; only their numbers of edges show in the stanza
                    for arrangement in _arrangements([multiplicity[vertex][w] for w in fresh]):
                        new_labels, new_order, new_cells = labels, order, cells
                        forward = list(known)
                        if fresh:
                            new_labels, new_order, new_cells = labels[:], order[:], list(cells)
                            for position, times in enumerate(arrangement):
                                forward.extend([used + position] * times)
                            for times in sorted(set(arrangement)):
                                cell_labels = tuple(used + position for position, other in enumerate(arrangement) if other == times)
                                cell_vertices = tuple(w for w in fresh if multiplicity[vertex][w] == times)
                                if len(cell_vertices) == 1:
                                    new_labels[cell_vertices[0]], new_order[cell_labels[0]] = cell_labels[0], cell_vertices[0]
                                else:
                                    new_cells.append((cell_labels, cell_vertices))
                                    for w in cell_vertices:
                                        new_labels[w] = _OPEN
                        forward.sort()
                        stanza = ("e" if vertex in with_leg else "") + "".join(map(str, forward))
                        children.append((stream + stanza, bare + stanza + "|", new_labels, new_order, new_cells, used + len(fresh)))
                        if len(children) > step_limit:
                            raise _too_symmetric()
        budget -= len(children)
        if budget < 0:
            raise _too_symmetric()
        # Keep the labellings whose string without "|" starts with the smallest one.  Every
        # other labelling differs from the smallest at a character that both have, so all
        # its completions are larger.  The place of the "|" cannot decide before the end.
        # (The order of Python for these strings is the first level of `_order_key`.)
        smallest = min(child[0] for child in children)
        states = [child for child in children if child[0].startswith(smallest)]
    smallest = min(state[0] for state in states)
    complete = [state for state in states if state[0] == smallest]
    best = min((state[1] for state in complete), key=_order_key)
    return best, [state[3] for state in complete if state[1] == best]


def _too_symmetric() -> RequestError:
    return RequestError(
        "graph_too_symmetric",
        "the canonical index of this graph needs too many vertex labellings; "
        "the search by graph takes smaller or less symmetric graphs",
    )


def _orders_of(labels: List[str], once: Set[str]) -> Iterator[Tuple[str, ...]]:
    """The orders of the labels of parallel edges that can give different colour strings.

    Equal labels are not exchanged.  Labels in `once` occur nowhere else in the graph, so
    each gets a new number wherever it stands, and exchanging two of them changes nothing:
    they keep one fixed order among themselves.
    """
    lone = sorted(label for label in labels if label in once)
    kinds = sorted(set("" if label in once else label for label in labels))  # "" marks the place of a lone label
    for sequence in _arrangements([kinds.index("" if label in once else label) for label in labels]):
        places = iter(lone)
        yield tuple(next(places) if kinds[kind] == "" else kinds[kind] for kind in sequence)


def _number_of_orders(labels: List[str], once: Set[str]) -> int:
    """How many orders `_orders_of` yields: a multinomial coefficient."""
    kinds: Dict[str, int] = {}
    for label in labels:
        key = "" if label in once else label
        kinds[key] = kinds.get(key, 0) + 1
    number = math.factorial(len(labels))
    for times in kinds.values():
        number //= math.factorial(times)
    return number


def _colour_string(tokens: List[Any]) -> Tuple[str, Dict[Any, str]]:
    """The colour string of a sequence of tokens, and the number that each mass got.

    The tokens "0" and "|" pass through; every other token gets 1, 2, ... in the order of
    first appearance.
    """
    numbers: Dict[Any, str] = {}
    pieces: List[str] = []
    for token in tokens:
        if token == "0" or token == "|":
            pieces.append(token)
            continue
        number = numbers.get(token)
        if number is None:
            number = numbers[token] = str(len(numbers) + 1)
        pieces.append(number)
    return "".join(pieces) + "|", numbers


def _minimal_colouring(
    orders: List[List[int]], masses: Dict[Tuple[int, int], List[str]], leg: Dict[int, Any]
) -> Tuple[str, List[int], Dict[Any, str]]:
    """The smallest colour string over the given labellings and over the orders of parallel edges.

    Returns the colour string, the labelling that gives it, and the number of each mass.
    """
    used: Dict[Any, int] = {}
    for token in list(leg.values()) + [label for labels in masses.values() for label in labels]:
        used[token] = used.get(token, 0) + 1
    once = {token for token, times in used.items() if times == 1 and isinstance(token, str) and token != "0"}
    choices = {pair: 1 if len(labels) == 1 else _number_of_orders(labels, once) for pair, labels in masses.items()}
    total = len(orders) * (len(orders[0]) + sum(used.values()))  # labellings times the length of a colour string
    for number in choices.values():
        total *= number
        if total > MAX_COLOUR_TOKENS:
            raise RequestError(
                "graph_too_symmetric",
                "the canonical index of this graph needs too many orders of its parallel edges; "
                "the search by graph takes graphs with fewer parallel edges of different masses",
            )
    alternatives = {pair: list(_orders_of(labels, once)) for pair, labels in masses.items() if choices[pair] > 1}
    by_vertex: Dict[int, List[Tuple[int, int]]] = {}
    for pair in masses:
        by_vertex.setdefault(pair[0], []).append(pair)
        if pair[1] != pair[0]:
            by_vertex.setdefault(pair[1], []).append(pair)

    best_key: Optional[Tuple[str, str]] = None
    best: Tuple[str, List[int], Dict[Any, str]] = ("", [], {})
    for order in orders:
        label_of = {vertex: label for label, vertex in enumerate(order)}
        # the tokens of this labelling: fixed runs, and places where parallel edges choose an order
        fixed: List[List[Any]] = [[]]
        open_groups: List[List[Tuple[str, ...]]] = []
        for label, vertex in enumerate(order):
            if label > 0:
                fixed[-1].append("|")
            if vertex in leg:
                fixed[-1].append(leg[vertex])
            later = []
            for pair in by_vertex.get(vertex, []):
                other = pair[1] if pair[0] == vertex else pair[0]
                if label_of[other] >= label:
                    later.append((label_of[other], pair))
            for _, pair in sorted(later):
                if pair in alternatives:
                    open_groups.append(alternatives[pair])
                    fixed.append([])
                else:
                    fixed[-1].extend(masses[pair])
        for combination in itertools.product(*open_groups):
            tokens = list(fixed[0])
            for group, run in zip(combination, fixed[1:]):
                tokens.extend(group)
                tokens.extend(run)
            text, numbers = _colour_string(tokens)
            key = _order_key(text)
            if best_key is None or key < best_key:
                best_key, best = key, (text, order, numbers)
    return best


def canonical_index(edges: Any, nodes: Any) -> Dict[str, Any]:
    """The CNickelIndex of a graph, as the package computes it for the keys of the library.

    Two graphs get the same index if they differ by the numbering of the vertices, by the
    order of edges and nodes, or by a renaming of the masses that keeps equal masses equal,
    different masses different, and zero zero.  The colours see nothing else of a label:
    ``m`` and ``M`` are two names like any other two, and a label has the same colour on
    an internal edge and on an external leg.  Several legs on one vertex count as one leg
    with a mass of its own, whatever their labels; if a graph has several legs and all sit
    on one vertex, it counts as a vacuum graph.

    Parameters
    ----------
    edges : list
        ``[[a, b, label], ...]``: an edge between the vertices ``a`` and ``b`` (integers)
        with a mass label.  A label is ``"0"`` (or the number 0), ``"m"``, ``"M"``,
        ``"m[i]"`` or ``"M[i]"``.  Any other name of ASCII letters, with or without one
        index, is accepted too, since a few entries of the library have such labels.
    nodes : list
        ``[[v, label], ...]``: an external leg on vertex ``v`` with a mass label.  An
        empty list for a vacuum graph.

    Returns
    -------
    dict
        ``cni``: the index.  ``topology``: its part before the colon.  ``vertex_map``:
        for each vertex of the input its canonical label, which is the position of its
        stanza in the index, counted from 0.  ``colours``: for each mass label on an edge
        or on a leg that stands alone on its vertex, its token in the colour string.
        ``combined``: for each vertex with several legs the token of their combined mass.
        ``dropped_legs``: whether all legs sat on one vertex and so do not count.

    Raises
    ------
    RequestError
        ``bad_graph``, ``bad_label`` or ``too_large`` for an input that is no connected
        graph of the stated form.  ``graph_too_symmetric`` if the search exceeds its
        limits on time and memory: this happens for graphs with very many equivalent
        labellings, such as a complete graph on 9 vertices, a vertex with 9 or more
        neighbours that are leaves, or a long tree; no graph of the library comes near.
    """
    return _canonical(*_checked_graph(edges, nodes))


def _canonical(edge_list: List[Tuple[int, int, str]], node_list: List[Tuple[int, str]]) -> Dict[str, Any]:
    """`canonical_index` for edges and nodes that `_checked_graph` returned."""
    vertices = sorted({vertex for a, b, _ in edge_list for vertex in (a, b)})
    place = {vertex: position for position, vertex in enumerate(vertices)}
    count = len(vertices)

    legs_at: Dict[int, List[str]] = {}
    for vertex, label in node_list:
        legs_at.setdefault(place[vertex], []).append(label)
    leg: Dict[int, Any] = {}
    if not (len(legs_at) == 1 and len(next(iter(legs_at.values()))) > 1):  # else all legs sit on one vertex: vacuum
        for position, labels in legs_at.items():
            # a tuple cannot equal a label, so the combined mass is a mass of its own
            leg[position] = labels[0] if len(labels) == 1 else ("legs", vertices[position])

    multiplicity: List[Dict[int, int]] = [{} for _ in range(count)]
    masses: Dict[Tuple[int, int], List[str]] = {}
    for a, b, label in edge_list:
        u, w = sorted((place[a], place[b]))
        masses.setdefault((u, w), []).append(label)
        multiplicity[u][w] = multiplicity[u].get(w, 0) + 1
        if u != w:
            multiplicity[w][u] = multiplicity[w].get(u, 0) + 1

    bare, orders = _minimal_labellings(count, multiplicity, set(leg))
    colour, order, numbers = _minimal_colouring(orders, masses, leg)
    colours = {token: number for token, number in numbers.items() if isinstance(token, str)}
    if any(label == "0" for _, _, label in edge_list) or "0" in leg.values():
        colours["0"] = "0"
    return {
        "cni": bare + ":" + colour,
        "topology": bare,
        "vertex_map": {vertices[position]: label for label, position in enumerate(order)},
        "colours": colours,
        "combined": {token[1]: number for token, number in numbers.items() if isinstance(token, tuple)},
        "dropped_legs": bool(legs_at) and not leg,
    }


# ---------------------------------------------------------------------------
# The index
# ---------------------------------------------------------------------------

def _cut(value: Any, limit: int) -> Optional[str]:
    """The first `limit` characters of a string, or None for anything else.

    A character that UTF-8 cannot encode (half of a surrogate pair) becomes "?", so that
    every text that leaves this module can be written out.
    """
    return value[:limit].encode("utf-8", "replace").decode("utf-8") if isinstance(value, str) else None


def _strings(value: Any, limit: int) -> List[str]:
    """The strings of a list, each cut to `limit` characters."""
    if not isinstance(value, list):
        return []
    return [_cut(item, limit) or "" for item in value if isinstance(item, str)]


def _whole(value: Any) -> Optional[int]:
    """A count from 0 to a million as it is, anything else as None."""
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 10 ** 6 else None


def _scan(library: str) -> Tuple[List[Tuple[str, str]], int, str]:
    """The configuration directories that hold an entry.json, the newest change, and a digest.

    Returns the sorted pairs (topology directory, configuration directory); the largest
    modification time, in nanoseconds, of the files and directories of the library; and a
    SHA-256 digest of the name, modification time, size and inode number of every file in
    the configuration directories.  The digest changes whenever the number of entries or
    the newest time does, and also when a file changes below a newer one (a file dated
    ahead, a copy that keeps an old date).  Symbolic links are not followed.
    """
    found: List[Tuple[str, str]] = []
    seen: List[Tuple[Any, ...]] = []
    try:
        newest = os.lstat(library).st_mtime_ns
        with os.scandir(library) as listing:
            topologies = sorted(listing, key=lambda item: item.name)
    except OSError:
        return [], 0, ""
    for topology in topologies:
        try:
            newest = max(newest, topology.stat(follow_symlinks=False).st_mtime_ns)
            if not topology.is_dir(follow_symlinks=False):
                continue
            with os.scandir(topology.path) as listing:
                configurations = sorted(listing, key=lambda item: item.name)
        except OSError:
            continue
        for configuration in configurations:
            try:
                newest = max(newest, configuration.stat(follow_symlinks=False).st_mtime_ns)
                if not configuration.is_dir(follow_symlinks=False):
                    continue
                with os.scandir(configuration.path) as listing:
                    files = list(listing)
            except OSError:
                continue
            has_entry = False
            for item in files:
                try:
                    status = item.stat(follow_symlinks=False)
                    newest = max(newest, status.st_mtime_ns)
                    seen.append((topology.name, configuration.name, item.name, status.st_mtime_ns, status.st_size, status.st_ino))
                    has_entry = has_entry or (item.name == "entry.json" and item.is_file(follow_symlinks=False))
                except OSError:
                    continue
            if has_entry and _DIRECTORY.fullmatch(topology.name) and _DIRECTORY.fullmatch(configuration.name):
                found.append((topology.name, configuration.name))
    return found, newest, hashlib.sha256(repr(sorted(seen)).encode("utf-8", "backslashreplace")).hexdigest()


def _read(path: str, limit: int = MAX_FILE_BYTES) -> Any:
    """The JSON content of a file, or None if it is missing, a link, no regular file, too large or no JSON.

    The file is opened without following a link and without waiting (a pipe cannot block
    the call), and at most `limit` bytes are read from it.  An integer of more than 20
    digits and the constants NaN and Infinity read as None, so that no number of a
    submission is costly to convert or impossible to write out.
    """
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                return None
            pieces: List[bytes] = []
            wanted = limit + 1
            while wanted > 0:
                piece = os.read(descriptor, min(wanted, 1 << 20))
                if not piece:
                    break
                pieces.append(piece)
                wanted -= len(piece)
        finally:
            os.close(descriptor)
        if wanted <= 0:
            return None
        return json.loads(
            b"".join(pieces).decode("utf-8"),
            parse_int=lambda digits: int(digits) if len(digits) <= MAX_DIGITS else None,
            parse_constant=lambda name: None,
        )
    except (OSError, ValueError, RecursionError):
        return None


def _no_library(root: Any) -> RequestError:
    return RequestError(
        "no_library",
        "%s has no entries; run STSyncLibrary[] in Mathematica to download the library"
        % os.path.join(str(root)[:200], LIBRARY_DIR),
    )


def _package(root: Any) -> str:
    """The directory of the package if it is a usable path, or a refusal."""
    try:
        usable = isinstance(root, str) and root != "" and "\0" not in root and os.fsencode(root) != b""
    except ValueError:
        usable = False
    if not usable:
        raise RequestError("no_library", "the directory of the package is not known, so its library cannot be read; set SUBTROPICA_ROOT")
    return root


def _stored_results(entry: Dict[str, Any], stored: Any) -> List[Tuple[str, Dict[str, Any], Dict[str, Any], str]]:
    """The computed results of an entry whose expression is stored, at most 20 of them.

    A record of ``Results`` in entry.json counts if it has no ``resultType`` (a singularity
    analysis has ``"singularities"``, a proposed alphabet ``"proposed-alphabet"``), has a
    ``resultDataId``, and results.json holds under this id a non-empty ``resultCompressed``
    or ``resultInputForm``.  ui/app.js asks for the same two fields before it reuses a
    stored result.  On the library of 2026-12-28 the test selects 405 records in 380 of the
    1,107 entries: 225 with ``resultCompressed`` and 180 with ``resultInputForm``.  The
    count ``computedResults`` in library-bundled/_stats.json is 417: it includes 12 records
    that keep a closed-form value in entry.json and have no expression in results.json.

    Returns a list of (id, record of entry.json, record of results.json, name of the field
    that holds the expression).
    """
    records = stored.get("Results") if isinstance(stored, dict) else None
    out: List[Tuple[str, Dict[str, Any], Dict[str, Any], str]] = []
    if not isinstance(records, dict) or not isinstance(entry.get("Results"), list):
        return out
    seen: Set[str] = set()
    for record in entry["Results"]:
        if len(out) == MAX_RESULTS:
            break
        if not isinstance(record, dict) or record.get("resultType") is not None:
            continue
        identifier = record.get("resultDataId")
        if not isinstance(identifier, str) or _RESULT_ID.fullmatch(identifier) is None or identifier in seen:
            continue
        data = records.get(identifier)
        if not isinstance(data, dict):
            continue
        for field in ("resultCompressed", "resultInputForm"):
            if isinstance(data.get(field), str) and data[field]:
                out.append((identifier, record, data, field))
                seen.add(identifier)
                break
    return out


def _index_record(library: str, topology_dir: str, config_dir: str) -> Optional[Dict[str, Any]]:
    """The record of the index for one configuration, or None if its entry.json is unusable.

    An entry is usable only in the directory that its CNickelIndex names (the index with
    "_" for "|"), so that no entry can stand in for another.
    """
    directory = os.path.join(library, topology_dir, config_dir)
    entry = _read(os.path.join(directory, "entry.json"))
    if not isinstance(entry, dict):
        return None
    cni = entry.get("CNickelIndex")
    if not isinstance(cni, str) or _CNI.fullmatch(cni) is None or (topology_dir + ":" + config_dir).replace("_", "|") != cni:
        return None
    names = _strings(entry.get("Names"), NAME_CHARS)
    canonical = _cut(entry.get("CanonicalName"), NAME_CHARS)
    references = _strings(entry.get("References"), REFERENCE_CHARS)
    # the stored text of the graph enters the index only if it is a graph: no other text passes
    edges: Any = entry.get("edges")
    nodes: Any = entry.get("nodes")
    legs: Optional[int] = None
    try:
        legs = len(parse_graph_text(edges, nodes)["nodes"])
    except RequestError:
        edges, nodes = None, None
    order = entry.get("EpsilonOrder")
    results: List[Tuple[str, Dict[str, Any], Dict[str, Any], str]] = []
    listed = entry["Results"] if isinstance(entry.get("Results"), list) else []
    if any(isinstance(record, dict) and record.get("resultDataId") for record in listed):
        results = _stored_results(entry, _read(os.path.join(directory, "results.json")))
    return {
        "cni": cni,
        "topology_dir": topology_dir,
        "config_dir": config_dir,
        "name": canonical or (names[0] if names else None),
        "names": names[:MAX_NAMES],
        "loops": _whole(entry.get("Loops")),
        "legs": legs,
        "propagators": _whole(entry.get("NumPropagators")),
        "mass_scales": _whole(entry.get("MassScales")),
        "function_class": _cut(entry.get("FunctionClass"), CLASS_CHARS),
        "epsilon_order": _cut(order if isinstance(order, str) else str(order) if type(order) is int else None, ORDER_CHARS),
        "edges": edges,
        "nodes": nodes,
        "references": references[:MAX_REFERENCES],
        "has_result": bool(results),
        "result_ids": [identifier for identifier, _, _, _ in results],
        # what the free-text search reads: the index, all names and all references, in lower case
        "text": "\n".join([cni] + ([canonical] if canonical else []) + names + references).lower()[:TEXT_CHARS],
    }


def _usable(record: Any) -> bool:
    """Whether a record that was read from the cache has the form that `_index_record` gives."""
    if not isinstance(record, dict):
        return False
    for key, needed in (("cni", True), ("topology_dir", True), ("config_dir", True), ("text", True), ("name", False),
                        ("function_class", False), ("epsilon_order", False), ("edges", False), ("nodes", False)):
        if not (isinstance(record.get(key), str) or (not needed and record.get(key) is None)):
            return False
    for key in ("names", "references", "result_ids"):
        if not isinstance(record.get(key), list) or not all(isinstance(item, str) for item in record[key]):
            return False
    for key in ("loops", "legs", "propagators", "mass_scales"):
        if record.get(key) is not None and _whole(record[key]) is None:
            return False
    return (
        isinstance(record.get("has_result"), bool)
        and _CNI.fullmatch(record["cni"]) is not None
        and _DIRECTORY.fullmatch(record["topology_dir"]) is not None
        and _DIRECTORY.fullmatch(record["config_dir"]) is not None
        and (record["topology_dir"] + ":" + record["config_dir"]).replace("_", "|") == record["cni"]
    )


def _assemble(records: List[Dict[str, Any]], skipped: List[str]) -> Dict[str, Any]:
    """The index for a list of records: the records with their lookup tables and counts."""
    entries: List[Dict[str, Any]] = []
    by_cni: Dict[str, int] = {}
    by_topology: Dict[str, List[int]] = {}
    for record in records:
        if record["cni"] in by_cni:
            continue
        by_cni[record["cni"]] = len(entries)
        by_topology.setdefault(record["cni"].split(":", 1)[0], []).append(len(entries))
        entries.append(record)
    return {
        "format": INDEX_FORMAT,
        "configurations": len(entries),
        "topologies": len(by_topology),
        "with_result": sum(1 for record in entries if record["has_result"]),
        "entries": entries,
        "by_cni": by_cni,
        "by_topology": by_topology,
        "skipped": skipped[:50],
    }


def build_index(root: str) -> Dict[str, Any]:
    """Read every entry of the library and build the index.

    Parameters
    ----------
    root : str
        The directory of the package; the library is ``<root>/library-bundled``.

    Returns
    -------
    dict
        ``entries``: one record for each configuration, sorted by directory, with the keys
        ``cni``, ``topology_dir``, ``config_dir``, ``name``, ``names``, ``loops``, ``legs``,
        ``propagators``, ``mass_scales``, ``function_class``, ``epsilon_order``, ``edges``
        and ``nodes`` (the stored text, or None if it is not a graph), ``references``,
        ``has_result``, ``result_ids`` and ``text`` (the lower-case text of the free-text
        search).  ``by_cni``: the position of each CNickelIndex in ``entries``.
        ``by_topology``: the positions of the configurations of each Nickel index.
        ``configurations``, ``topologies``, ``with_result``: counts.  ``skipped``: at most
        50 directories whose entry.json is unusable.  ``format``: the version of this
        layout.

    Raises
    ------
    RequestError
        ``no_library`` if the library has no entries.
    """
    library = os.path.join(_package(root), LIBRARY_DIR)
    records: List[Dict[str, Any]] = []
    skipped: List[str] = []
    for topology_dir, config_dir in _scan(library)[0]:
        try:
            record = _index_record(library, topology_dir, config_dir)
        except Exception:  # whatever an entry holds, it must not hide the other entries
            record = None
        if record is None:
            skipped.append("%s/%s" % (topology_dir, config_dir))
        else:
            records.append(record)
    if not records:
        raise _no_library(root)
    return _assemble(records, skipped)


def load_index(root: str, home: str) -> Dict[str, Any]:
    """The index of the library, from the cache if the library did not change.

    The cache is ``<home>/library-index.json``.  It is rebuilt when the number of
    entry.json files or the newest modification time under ``<root>/library-bundled``
    differs from the value that the cache recorded, when the digest of the names, times
    and sizes of the files of the entries differs, and when the cache is missing,
    unreadable, of another format, or of another package directory.  If the data directory
    cannot be created or written, the index is built on every call.

    Parameters
    ----------
    root : str
        The directory of the package.
    home : str
        The data directory of the plugin.

    Returns
    -------
    dict
        The index, as ``build_index`` returns it.

    Raises
    ------
    RequestError
        ``no_library`` if the library has no entries, ``bad_home`` if the data directory
        is not a directory of this user.
    """
    found, newest, digest = _scan(os.path.join(_package(root), LIBRARY_DIR))
    if not found:
        raise _no_library(root)
    stamp = {"format": INDEX_FORMAT, "root": os.path.realpath(root), "files": len(found), "newest": newest, "digest": digest}
    try:
        store.ensure_home(home)  # the cache counts only in a directory that belongs to this user
    except (OSError, TypeError, ValueError):
        return build_index(root)
    path = os.path.join(home, CACHE_NAME)
    cached = _read(path, MAX_CACHE_BYTES)
    if isinstance(cached, dict) and all(cached.get(key) == value for key, value in stamp.items()):
        records, skipped = cached.get("entries"), cached.get("skipped")
        if (
            isinstance(records, list) and records and all(_usable(record) for record in records)
            and isinstance(skipped, list) and all(isinstance(name, str) for name in skipped)
        ):
            return _assemble(records, skipped)
    index = build_index(root)
    try:
        store.write_json(path, dict(stamp, entries=index["entries"], skipped=index["skipped"]))
    except OSError:
        pass  # the index is valid without its cache; the next call builds it again
    return index


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

def _record_of(index: Dict[str, Any], cni: Any) -> Dict[str, Any]:
    if not isinstance(cni, str):
        raise RequestError("bad_cni", "cni must be a CNickelIndex of the library, such as \"e12|e3|e3|e|:000|00|00|0|\"")
    position = index["by_cni"].get(cni)
    if position is None:
        raise RequestError("unknown_cni", "the library has no entry %s" % (cni if _CNI.fullmatch(cni) else repr(cni[:60])))
    return index["entries"][position]


def _row(record: Dict[str, Any]) -> Dict[str, Any]:
    """The compact row of a search for one record of the index."""
    row = {key: record.get(key) for key in ("cni", "name", "loops", "legs", "mass_scales", "function_class", "epsilon_order", "has_result")}
    row["references"] = list(record.get("references") or [])[:2]
    return row


def _filter_integer(value: Any, what: str) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise RequestError("bad_type", "%s must be an integer" % what)
    if not 0 <= value <= 999:
        raise RequestError("out_of_range", "%s must lie between 0 and 999" % what)
    return value


def _filter_text(value: Any, what: str, pattern: Optional[Any] = None) -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str):
        raise RequestError("bad_type", "%s must be a string" % what)
    if len(value) > MAX_QUERY:
        raise RequestError("too_long", "%s has more than %d characters" % (what, MAX_QUERY))
    if pattern is not None and pattern.fullmatch(value.strip()) is None:
        raise RequestError("bad_value", "%s must be a Nickel index such as \"e12|e3|e3|e|\" or a CNickelIndex" % what)
    return value.strip()


def _gives(graph: Graph, cni: str) -> bool:
    """Whether a graph has the given CNickelIndex."""
    try:
        return canonical_index(graph["edges"], graph["nodes"])["cni"] == cni
    except RequestError:
        return False


def _label_maps(
    found: Dict[str, Any], edge_list: List[Tuple[int, int, str]], node_list: List[Tuple[int, str]], record: Dict[str, Any]
) -> Optional[Dict[str, Any]]:
    """The maps from the vertices and masses of a searched graph to those of the entry with its index.

    Returns None if the maps do not carry the searched graph onto the stored one.  This
    happens only when numbers of two digits run together in the index, so that two
    graphs share it.
    """
    try:
        graph = parse_graph_text(record.get("edges"), record.get("nodes"))
        stored_edges, stored_nodes = _checked_graph(graph["edges"], graph["nodes"])
        own = _canonical(stored_edges, stored_nodes)
    except RequestError:
        own = {"cni": None}
    if own["cni"] != found["cni"]:
        return {"vertex_map": None, "mass_map": None,
                "notes": ["the stored graph of this entry does not give the index of the entry, so no map of labels is offered"]}
    vertex_of = {label: vertex for vertex, label in own["vertex_map"].items()}
    label_of = {number: label for label, number in own["colours"].items()}
    vertex_map = {vertex: vertex_of[label] for vertex, label in sorted(found["vertex_map"].items())}
    mass_map = {label: label_of[number] for label, number in sorted(found["colours"].items()) if number in label_of}
    combined = sorted(set(found["combined"]) | {vertex for vertex, image in vertex_map.items() if image in own["combined"]})
    merged = {vertex_map[vertex] for vertex in combined}
    single = [] if found["dropped_legs"] else [(vertex, label) for vertex, label in node_list if vertex_map[vertex] not in merged]
    stored_single = [] if own["dropped_legs"] else [(vertex, label) for vertex, label in stored_nodes if vertex not in merged]
    try:
        carried = (
            sorted(tuple(sorted((vertex_map[a], vertex_map[b]))) + (mass_map[label],) for a, b, label in edge_list)
            == sorted(tuple(sorted((a, b))) + (label,) for a, b, label in stored_edges)
            and sorted((vertex_map[vertex], mass_map[label]) for vertex, label in single) == sorted(stored_single)
        )
    except KeyError:
        carried = False
    if not carried:
        return None
    out: Dict[str, Any] = {"vertex_map": vertex_map, "mass_map": mass_map}
    if combined:
        # the mass of one side's leg is the invariant mass of the other side's legs on that vertex
        out["combined_legs"] = [[vertex, vertex_map[vertex]] for vertex in combined]
    return out


def _search_by_graph(index: Dict[str, Any], edges: Any, nodes: Any, limit: int) -> Dict[str, Any]:
    if edges is None or nodes is None:
        raise RequestError("bad_graph", "a search by graph needs both edges and nodes (nodes is an empty list for a vacuum graph)")
    edge_list, node_list = _checked_graph(edges, nodes)
    found = _canonical(edge_list, node_list)
    out: Dict[str, Any] = {"match": "none", "cni": found["cni"], "topology": found["topology"], "count": 0, "rows": []}
    notes: List[str] = []
    if found["dropped_legs"]:
        notes.append("all legs of the graph sit on one vertex, so it was searched as a vacuum graph")
    position = index["by_cni"].get(found["cni"])
    maps = _label_maps(found, edge_list, node_list, index["entries"][position]) if position is not None else None
    if maps is not None:
        out.update(match="exact", count=1, rows=[_row(index["entries"][position])])
        notes.extend(maps.pop("notes", []))
        out.update(maps)
    else:
        if position is not None:
            notes.append("an entry has this index with other masses: an index with numbers of two digits can stand for several graphs")
        positions = index["by_topology"].get(found["topology"])
        if positions:
            out["match"] = "topology"
            out["configurations_count"] = len(positions)
            out["configurations"] = [_row(index["entries"][place]) for place in positions[:limit]]
    if notes:
        out["notes"] = notes
    return out


def search(
    index: Dict[str, Any],
    /,
    query: Optional[str] = None,
    nickel: Optional[str] = None,
    loops: Optional[int] = None,
    legs: Optional[int] = None,
    mass_scales: Optional[int] = None,
    function_class: Optional[str] = None,
    has_result: Optional[bool] = None,
    edges: Any = None,
    nodes: Any = None,
    limit: Optional[int] = DEFAULT_ROWS,
    **unknown: Any
) -> Dict[str, Any]:
    """Search the index by filters, or by a graph.

    Parameters
    ----------
    index : dict
        The index of ``build_index`` or ``load_index``.
    query : str, optional
        Free text.  Every word of it must occur, in any case, in the names, the canonical
        name, the references or the CNickelIndex of an entry.
    nickel : str, optional
        A Nickel index (the part of a CNickelIndex before the colon), matched exactly; or,
        if it contains a colon, a whole CNickelIndex.
    loops, legs, mass_scales : int, optional
        Exact values.
    function_class : str, optional
        Whole words of the function class, in any case, where a hyphen joins two words to
        one: ``"elliptic"`` selects ``elliptic`` and ``elliptic multiple polylogarithms
        ...`` and not ``hyperelliptic``, and ``"MPL"`` does not select ``non-MPL``.  The
        empty string selects the entries without a class.
    has_result : bool, optional
        Whether a computed result is stored.
    edges, nodes : list, optional
        A graph, as ``canonical_index`` takes it.  The search is then by graph, and no
        other filter is allowed.
    limit : int
        The largest number of rows, from 1 to 100.

    Returns
    -------
    dict
        For filters: ``count``, the number of matches, and ``rows``, at most ``limit`` of
        them, each with ``cni``, ``name``, ``loops``, ``legs``, ``mass_scales``,
        ``function_class``, ``epsilon_order``, ``has_result`` and the first two
        ``references``.  With a query, the rows come in four groups: an entry one of whose
        names is the query, then entries whose first name contains every word, then
        entries whose other names do, then the rest.  Within a group the smaller graphs
        come first.

        For a graph: ``cni`` and ``topology`` of the graph, and ``match``.  ``"exact"``: the
        entry with this index is the one row; ``vertex_map`` gives for each vertex of the
        input the vertex of the entry; ``mass_map`` gives the label of the entry for each
        mass label that the input has on an edge or on a leg that stands alone on its
        vertex; ``combined_legs`` lists the pairs of vertices where one side has several
        legs in place of one.  ``"topology"``: the library has the graph with other masses,
        and ``configurations`` holds the rows of these entries (``configurations_count``
        of them in all).  ``"none"``: the library does not have the graph.  ``notes``,
        where present, says what the answer leaves open.

    Raises
    ------
    RequestError
        For a filter of the wrong type or range, and as ``canonical_index`` for a graph.
    """
    if unknown:
        raise RequestError(
            "unknown_key",
            "unknown filter(s) %s; the filters are query, nickel, loops, legs, mass_scales, function_class, "
            "has_result, edges, nodes and limit" % ", ".join(sorted(repr(str(key)[:40]) for key in list(unknown)[:8])),
        )
    if limit is None:
        limit = DEFAULT_ROWS
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise RequestError("bad_type", "limit must be an integer")
    if not 1 <= limit <= MAX_ROWS:
        raise RequestError("out_of_range", "limit must lie between 1 and %d" % MAX_ROWS)
    query = _filter_text(query, "query")
    nickel = _filter_text(nickel, "nickel", _CNI)
    function_class = _filter_text(function_class, "function_class")
    loops = _filter_integer(loops, "loops")
    legs = _filter_integer(legs, "legs")
    mass_scales = _filter_integer(mass_scales, "mass_scales")
    if has_result is not None and not isinstance(has_result, bool):
        raise RequestError("bad_type", "has_result must be true or false")

    if edges is not None or nodes is not None:
        given = [name for name, value in (("query", query), ("nickel", nickel), ("loops", loops), ("legs", legs),
                                          ("mass_scales", mass_scales), ("function_class", function_class),
                                          ("has_result", has_result)) if value is not None]
        if given:
            raise RequestError("bad_search", "a search by graph takes no other filter; drop %s" % ", ".join(given))
        return _search_by_graph(index, edges, nodes, limit)

    words = query.lower().split() if query else []
    whole = " ".join(words)
    wanted_class = None
    if function_class is not None:
        # the words of the filter as a run of whole words of the class
        wanted_class = re.compile(r"(?<![0-9a-z-])%s(?![0-9a-z])" % re.escape(function_class.lower()))
    matches: List[Tuple[Tuple[Any, ...], Dict[str, Any]]] = []
    for record in index["entries"]:
        if nickel is not None and record["cni"] != nickel and (":" in nickel or record["cni"].split(":", 1)[0] != nickel):
            continue
        if loops is not None and record.get("loops") != loops:
            continue
        if legs is not None and record.get("legs") != legs:
            continue
        if mass_scales is not None and record.get("mass_scales") != mass_scales:
            continue
        if has_result is not None and bool(record.get("has_result")) != has_result:
            continue
        if wanted_class is not None:
            stored_class = (record.get("function_class") or "").lower()
            if (stored_class != "") if function_class == "" else (wanted_class.search(stored_class) is None):
                continue
        text = record.get("text") or ""
        if any(word not in text for word in words):
            continue
        rank = 0
        if words:
            name = (record.get("name") or "").lower()
            names = [item.lower() for item in record.get("names") or []]
            if whole == name or whole in names:
                rank = 0
            elif all(word in name for word in words):
                rank = 1
            elif all(any(word in item for item in names) for word in words):
                rank = 2
            else:
                rank = 3
        size = tuple(record.get(key) if record.get(key) is not None else 999 for key in ("loops", "propagators", "legs", "mass_scales"))
        matches.append(((rank,) + size + (record["cni"],), record))
    matches.sort(key=lambda match: match[0])
    return {"count": len(matches), "rows": [_row(record) for _, record in matches[:limit]]}


# ---------------------------------------------------------------------------
# One entry
# ---------------------------------------------------------------------------

def graph_of(index: Dict[str, Any], cni: Any) -> Graph:
    """The graph of an entry as lists, read from the stored text in the index.

    Returns ``{"edges": [[a, b, label], ...], "nodes": [[v, label], ...]}``.  Raises
    ``unknown_cni`` if the library has no such entry, and ``bad_library_graph`` if the
    stored text is not a graph or is a graph with another index than the entry, so that
    no caller computes another integral than the index names.
    """
    record = _record_of(index, cni)
    graph = parse_graph_text(record.get("edges"), record.get("nodes"))
    if not _gives(graph, record["cni"]):
        raise RequestError(
            "bad_library_graph",
            "the stored graph of the entry %s does not give this index; send the graph itself in place of the cni" % record["cni"],
        )
    return graph


def address_of(index: Dict[str, Any], cni: Any) -> Tuple[str, str, List[str]]:
    """Where an entry is in the library: (topology directory, configuration directory, result ids).

    The names are checked to be plain directory names, so that they cannot lead out of
    the library.  The ids are those of the stored computed results, in the order of
    entry.json.  Raises ``unknown_cni`` if the library has no such entry.
    """
    record = _record_of(index, cni)
    topology_dir, config_dir = record.get("topology_dir"), record.get("config_dir")
    for name in (topology_dir, config_dir):
        if not isinstance(name, str) or _DIRECTORY.fullmatch(name) is None:
            raise RequestError("bad_index", "the index of the library is damaged; delete %s in the data directory of the plugin" % CACHE_NAME)
    identifiers = [identifier for identifier in record.get("result_ids") or []
                   if isinstance(identifier, str) and _RESULT_ID.fullmatch(identifier)]
    return topology_dir, config_dir, identifiers


def _authors(value: Any) -> Optional[str]:
    """The authors of a literature record as one short string."""
    if isinstance(value, list):
        names = [author.get("full_name") if isinstance(author, dict) else author for author in value]
        names = [name for name in names if isinstance(name, str)]
        if len(names) > 4:
            names = names[:3] + ["et al."]
        value = "; ".join(names) if names else None
    return _cut(value, AUTHORS_CHARS)


def _arxiv(reference: Any) -> Optional[str]:
    """The arXiv number in the text of a reference, or None."""
    if not isinstance(reference, str):
        return None
    match = _ARXIV_NEW.search(reference) or _ARXIV_OLD.search(reference)
    return match.group(1) if match else None


def _plain(value: Any, limit: int) -> Any:
    """A truth value or a small integer as it is, a string cut to `limit` characters, else None."""
    if isinstance(value, bool) or (isinstance(value, int) and abs(value) <= 10 ** 6):
        return value
    return _cut(value, limit)


def get(index: Dict[str, Any], root: str, cni: Any, max_chars: int = 6000) -> Dict[str, Any]:
    """One configuration of the library in full.

    Parameters
    ----------
    index : dict
        The index of ``build_index`` or ``load_index``.
    root : str
        The directory of the package.
    cni : str
        The CNickelIndex of the entry.
    max_chars : int
        The largest number of characters of the TeX of each result.

    Returns
    -------
    dict
        The fields of the index for this entry (without ``text``), and

        ``graph``: ``{"edges": [[a, b, label], ...], "nodes": [[v, label], ...]}``, or None
        if the stored text is not a graph.  ``graph_note`` says so, or says that the
        stored graph does not give the index of the entry.

        ``records``: at most 12 literature records, each with ``reference``, ``authors``,
        ``texkey``, ``arxiv``, ``doi`` and ``description`` (cut to 300 characters);
        ``records_count`` is their number in the entry.

        ``results``: the stored computed results, each with ``id``, ``eps_order``,
        ``dimension``, ``st_version``, ``verified``, ``contributor``, ``normalization``,
        ``substitutions``, ``alphabet`` (at most 40 letters; ``alphabet_count`` in all),
        ``stored_as`` (the field of results.json that holds the expression), ``tex`` (cut
        to ``max_chars``) and ``tex_chars`` (its full length).

        ``values``: closed-form values that the entry keeps without a stored expression,
        each with ``value``, ``normalization``, ``st_version`` and ``contributor``.

        Every text comes from a submission and is plain data.

    Raises
    ------
    RequestError
        ``unknown_cni`` if the library has no such entry, ``bad_cni`` if `cni` is no string.
    """
    if isinstance(max_chars, bool) or not isinstance(max_chars, int):
        raise RequestError("bad_type", "max_chars must be an integer")
    if not 0 <= max_chars <= MAX_TEX_CHARS:
        raise RequestError("out_of_range", "max_chars must lie between 0 and %d" % MAX_TEX_CHARS)
    record = _record_of(index, cni)
    topology_dir, config_dir, _ = address_of(index, cni)
    library = os.path.join(_package(root), LIBRARY_DIR)
    directory = os.path.join(library, topology_dir, config_dir)
    entry = None
    if os.path.realpath(directory) == os.path.join(os.path.realpath(library), topology_dir, config_dir):  # no link on the way
        entry = _read(os.path.join(directory, "entry.json"))
    if not isinstance(entry, dict) or entry.get("CNickelIndex") != record["cni"]:
        raise RequestError("unknown_cni", "the entry %s is no longer in the library as the index describes it; search again" % record["cni"])

    out: Dict[str, Any] = {key: value for key, value in record.items() if key != "text"}
    try:
        out["graph"] = parse_graph_text(record.get("edges"), record.get("nodes"))
        if not _gives(out["graph"], record["cni"]):
            out["graph_note"] = "the stored graph does not give the index of the entry"
    except RequestError:
        out["graph"] = None
        out["graph_note"] = "the entry stores no graph in the form that the plugin reads"

    literature = [item for item in entry["Records"] if isinstance(item, dict)] if isinstance(entry.get("Records"), list) else []
    out["records_count"] = len(literature)
    out["records"] = [
        {
            "reference": _cut(item.get("reference"), REFERENCE_CHARS),
            "authors": _authors(item.get("authors")),
            "texkey": _cut(item.get("texkey"), SHORT_CHARS),
            "arxiv": _arxiv(item.get("reference")),
            "doi": _cut(item.get("doi"), NOTE_CHARS),
            "description": _cut(item.get("description"), DESCRIPTION_CHARS),
        }
        for item in literature[:MAX_RECORDS]
    ]

    out["results"] = []
    stored = _read(os.path.join(directory, "results.json")) if record.get("result_ids") else None
    for identifier, item, data, field in _stored_results(entry, stored):
        tex = data["resultTeX"] if isinstance(data.get("resultTeX"), str) else ""
        letters = _strings(item.get("alphabet"), LETTER_CHARS)
        out["results"].append({
            "id": identifier,
            "eps_order": _plain(item.get("epsOrder"), SHORT_CHARS),
            "dimension": _cut(item.get("dimension"), SHORT_CHARS),
            "st_version": _cut(item.get("stVersion"), SHORT_CHARS),
            "verified": item.get("verified") if isinstance(item.get("verified"), bool) else None,
            "contributor": _cut(item.get("contributor"), SHORT_CHARS),
            "normalization": _cut(item.get("normalization"), NOTE_CHARS),
            "substitutions": _cut(item.get("substitutions"), NOTE_CHARS),
            "alphabet": letters[:MAX_LETTERS],
            "alphabet_count": len(letters),
            "stored_as": field,
            "tex": _cut(tex, max_chars),
            "tex_chars": len(tex),
        })
    out["values"] = [
        {
            "value": _cut(item.get("value"), NOTE_CHARS),
            "normalization": _cut(item.get("normalization"), NOTE_CHARS),
            "st_version": _cut(item.get("stVersion"), SHORT_CHARS),
            "contributor": _cut(item.get("contributor"), SHORT_CHARS),
        }
        for item in (entry.get("Results") if isinstance(entry.get("Results"), list) else [])
        if isinstance(item, dict) and item.get("resultType") is None and item.get("resultDataId") is None
        and isinstance(item.get("value"), str)
    ][:MAX_RESULTS]
    return out
