"""Recursive-descent parser for the expressions of a request.

No text of a request reaches the Wolfram kernel.  This module turns the text of an
expression into a syntax tree, and the runner builds the Wolfram expression from the tree
with ``Plus``, ``Times``, ``Power`` and a fixed table of symbols.

Grammar (Wolfram-like, ASCII only)::

    expr   := term (('+' | '-') term)*
    term   := unary (('*' | '/')? unary)*        juxtaposition multiplies
    unary  := ('+' | '-') unary | power
    power  := atom ('^' unary)?                  right-associative
    atom   := INT | NAME | NAME '[' INT ']' | '(' expr ')'

Tree nodes are JSON-compatible lists::

    ["int", "12"]            a non-negative integer, as a decimal string
    ["sym", "s12"]           a name
    ["idx", "m", 3]          an indexed name
    ["add", [node, ...]]
    ["mul", [node, ...]]
    ["pow", base, exponent]

A unary minus is ``["mul", [["int", "-1"], node]]`` and a quotient ``a/b`` is
``["mul", [a, ["pow", b, ["int", "-1"]]]]``.

The limits of this module act on the text and on the tree, before any kernel starts.
"""

import re
from fractions import Fraction
from typing import Any, Dict, List, Optional, Set, Tuple

from .errors import RequestError

Node = List[Any]

MAX_TEXT = 20000          # characters of one expression
MAX_INT_DIGITS = 50       # digits of one integer literal
MAX_DEPTH = 50            # nesting depth of the tree
MAX_NODES = 5000          # nodes of the tree
MAX_NAME = 32             # characters of a name
MAX_INDEX = 99            # largest index of an indexed name
MAX_EXPONENT = 20         # largest absolute value of a numeric exponent
MAX_EXPONENT_DENOMINATOR = 20
MAX_EPS_COEFFICIENT = 100  # bound on a and b in an exponent a + b eps
MAX_NUMBER_DIGITS = 60    # digits of numerator and denominator of an evaluated constant
MAX_DEGREE = 200          # bound on the total degree after nested powers
MAX_TERMS = 100000        # bound on the number of terms after expansion

_TOKEN = re.compile(r"\s*(?:(?P<int>[0-9]+)|(?P<name>[A-Za-z][A-Za-z0-9]*)|(?P<op>[-+*/^()\[\]]))")
_ALLOWED = re.compile(r"[A-Za-z0-9+\-*/^()\[\] \t]*")


def _tokenize(text: str) -> List[Tuple[str, str]]:
    """Split the text into (kind, value) tokens, or refuse it."""
    if not isinstance(text, str):
        raise RequestError("not_text", "an expression must be a string")
    if len(text) > MAX_TEXT:
        raise RequestError("too_long", "an expression has more than %d characters" % MAX_TEXT)
    if _ALLOWED.fullmatch(text) is None:
        bad = sorted(set(ch for ch in text if _ALLOWED.fullmatch(ch) is None))
        raise RequestError(
            "bad_character",
            "an expression may contain ASCII letters, digits, + - * / ^ ( ) [ ] and spaces; found %s"
            % ", ".join(repr(ch) for ch in bad[:8]),
        )
    tokens: List[Tuple[str, str]] = []
    pos = 0
    stripped_end = len(text.rstrip())
    while pos < stripped_end:
        match = _TOKEN.match(text, pos)
        if match is None:
            raise RequestError("syntax", "cannot read the expression at position %d" % pos)
        kind = match.lastgroup or ""
        value = match.group(kind)
        if kind == "int" and len(value) > MAX_INT_DIGITS:
            raise RequestError("integer_too_long", "an integer has more than %d digits" % MAX_INT_DIGITS)
        if kind == "name" and len(value) > MAX_NAME:
            raise RequestError("name_too_long", "a name has more than %d characters" % MAX_NAME)
        tokens.append((kind, value))
        pos = match.end()
    if not tokens:
        raise RequestError("empty", "an expression is empty")
    return tokens


class _Parser:
    """One pass over the tokens of one expression."""

    def __init__(self, tokens: List[Tuple[str, str]]) -> None:
        self.tokens = tokens
        self.pos = 0
        self.nodes = 0

    def peek(self) -> Optional[Tuple[str, str]]:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def take(self) -> Tuple[str, str]:
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def is_op(self, *symbols: str) -> bool:
        token = self.peek()
        return token is not None and token[0] == "op" and token[1] in symbols

    def node(self, node: Node) -> Node:
        self.nodes += 1
        if self.nodes > MAX_NODES:
            raise RequestError("too_large", "an expression has more than %d parts" % MAX_NODES)
        return node

    def expr(self, depth: int) -> Node:
        if depth > MAX_DEPTH:
            raise RequestError("too_deep", "an expression is nested more than %d levels deep" % MAX_DEPTH)
        terms = [self.term(depth)]
        while self.is_op("+", "-"):
            sign = self.take()[1]
            term = self.term(depth)
            terms.append(term if sign == "+" else self.node(["mul", [["int", "-1"], term]]))
        return terms[0] if len(terms) == 1 else self.node(["add", terms])

    def term(self, depth: int) -> Node:
        factors = [self.unary(depth)]
        while True:
            token = self.peek()
            if token is None:
                break
            if token[0] == "op" and token[1] in "*/":
                operator = self.take()[1]
                factor = self.unary(depth)
                factors.append(factor if operator == "*" else self.node(["pow", factor, ["int", "-1"]]))
            elif token[0] in ("int", "name") or (token[0] == "op" and token[1] == "("):
                # juxtaposition multiplies: "3 eps", "a x2", "2 (1 + x1)"
                factors.append(self.power(depth))
            else:
                break
        return factors[0] if len(factors) == 1 else self.node(["mul", factors])

    def unary(self, depth: int) -> Node:
        if depth > MAX_DEPTH:
            raise RequestError("too_deep", "an expression is nested more than %d levels deep" % MAX_DEPTH)
        if self.is_op("+"):
            self.take()
            return self.unary(depth + 1)
        if self.is_op("-"):
            self.take()
            return self.node(["mul", [["int", "-1"], self.unary(depth + 1)]])
        return self.power(depth)

    def power(self, depth: int) -> Node:
        base = self.atom(depth)
        if self.is_op("^"):
            self.take()
            exponent = self.unary(depth + 1)
            return self.node(["pow", base, exponent])
        return base

    def atom(self, depth: int) -> Node:
        token = self.peek()
        if token is None:
            raise RequestError("syntax", "the expression ends where a term should follow")
        kind, value = self.take()
        if kind == "int":
            return self.node(["int", value])
        if kind == "name":
            if self.is_op("["):
                self.take()
                index = self.peek()
                if index is None or index[0] != "int":
                    raise RequestError("bad_index", "the index of %s[...] must be a non-negative integer" % value)
                self.take()
                if not self.is_op("]"):
                    raise RequestError("bad_index", "%s[...] takes exactly one integer index" % value)
                self.take()
                number = int(index[1])
                if number > MAX_INDEX:
                    raise RequestError("bad_index", "the index of %s[...] is larger than %d" % (value, MAX_INDEX))
                return self.node(["idx", value, number])
            return self.node(["sym", value])
        if kind == "op" and value == "(":
            inner = self.expr(depth + 1)
            if not self.is_op(")"):
                raise RequestError("syntax", "a parenthesis is not closed")
            self.take()
            return inner
        raise RequestError("syntax", "unexpected %r in the expression" % value)


def parse(text: str) -> Node:
    """Parse one expression into a syntax tree and apply the limits on numbers and powers.

    Parameters
    ----------
    text : str
        The expression, for example ``"x1^eps (1 + x1 + a x2)^(-3 eps)"``.

    Returns
    -------
    list
        The syntax tree, as described in the module docstring.

    Raises
    ------
    RequestError
        If the text is outside the grammar or beyond a limit.  The ``code`` of the error
        names the reason.
    """
    parser = _Parser(_tokenize(text))
    tree = parser.expr(0)
    if parser.peek() is not None:
        raise RequestError("syntax", "unexpected %r in the expression" % parser.peek()[1])  # type: ignore[index]
    check_limits(tree)
    return tree


# ---------------------------------------------------------------------------
# Limits on the tree: constants, exponents, degree, number of terms
# ---------------------------------------------------------------------------

def _check_size(value: Fraction) -> Fraction:
    if len(str(abs(value.numerator))) > MAX_NUMBER_DIGITS or len(str(value.denominator)) > MAX_NUMBER_DIGITS:
        raise RequestError("number_too_large", "a number in the expression has more than %d digits" % MAX_NUMBER_DIGITS)
    return value


def constant(node: Node) -> Optional[Fraction]:
    """The value of a subtree without names, as an exact fraction, or None if it has names.

    Every intermediate value is bounded in size, and a division by zero is refused, so a
    text such as ``((2^20)^20)^20`` or ``1/(2-2)`` never produces a large or undefined
    number.
    """
    kind = node[0]
    if kind == "int":
        return Fraction(int(node[1]))
    if kind in ("sym", "idx"):
        return None
    if kind in ("add", "mul"):
        values = [constant(child) for child in node[1]]
        if any(value is None for value in values):
            return None
        total = Fraction(0) if kind == "add" else Fraction(1)
        for value in values:
            total = _check_size(total + value if kind == "add" else total * value)  # type: ignore[operator]
        return total
    if kind == "pow":
        base, exponent = constant(node[1]), constant(node[2])
        if base is None or exponent is None:
            return None
        if exponent.denominator != 1:
            raise RequestError("bad_power", "a number is raised to a fractional power")
        power = exponent.numerator
        if abs(power) > MAX_EXPONENT:
            raise RequestError("exponent_too_large", "a numeric exponent is larger than %d" % MAX_EXPONENT)
        if base == 0 and power < 0:
            raise RequestError("division_by_zero", "the expression divides by zero")
        if base == 0:
            return Fraction(0 if power > 0 else 1)
        # bound the size before computing: digits grow at most linearly in the power
        digits = max(len(str(abs(base.numerator))), len(str(base.denominator)))
        if digits * abs(power) > 4 * MAX_NUMBER_DIGITS:
            raise RequestError("number_too_large", "a power of a number has too many digits")
        return _check_size(base ** power)
    raise RequestError("internal", "unknown node %r" % (kind,))


def names(node: Node, found: Optional[Set[str]] = None) -> Set[str]:
    """The set of names in a tree.  An indexed name ``m[3]`` is reported as ``"m[3]"``."""
    if found is None:
        found = set()
    kind = node[0]
    if kind == "sym":
        found.add(node[1])
    elif kind == "idx":
        found.add("%s[%d]" % (node[1], node[2]))
    elif kind in ("add", "mul"):
        for child in node[1]:
            names(child, found)
    elif kind == "pow":
        names(node[1], found)
        names(node[2], found)
    return found


def eps_linear(node: Node, regulator: str = "eps") -> Optional[Tuple[Fraction, Fraction]]:
    """Coefficients (a, b) if the tree equals a + b*regulator, else None.

    Only sums, products with constants, and the regulator itself are accepted, so that an
    exponent is at most linear in the regulator.
    """
    value = constant(node)
    if value is not None:
        return (value, Fraction(0))
    kind = node[0]
    if kind == "sym":
        return (Fraction(0), Fraction(1)) if node[1] == regulator else None
    if kind == "add":
        a, b = Fraction(0), Fraction(0)
        for child in node[1]:
            part = eps_linear(child, regulator)
            if part is None:
                return None
            a, b = a + part[0], b + part[1]
        return (_check_size(a), _check_size(b))
    if kind == "mul":
        factor = Fraction(1)
        linear: Optional[Tuple[Fraction, Fraction]] = None
        for child in node[1]:
            value = constant(child)
            if value is not None:
                factor *= value
                continue
            if linear is not None:
                return None  # a product of two non-constant factors is not linear
            linear = eps_linear(child, regulator)
            if linear is None:
                return None
        if linear is None:
            return (_check_size(factor), Fraction(0))
        return (_check_size(factor * linear[0]), _check_size(factor * linear[1]))
    if kind == "pow":
        # a power with a constant value was handled above; x^(-1) with x = c*eps is not linear
        return None
    return None


def _multiset(terms: int, power: int) -> int:
    """Number of monomials of (sum of `terms` monomials)^power, capped above MAX_TERMS."""
    count = 1
    for step in range(1, power + 1):
        count = count * (terms + step - 1) // step
        if count > MAX_TERMS:
            return MAX_TERMS + 1
    return count


def _shape(node: Node, bases: Optional[List[int]] = None) -> Tuple[int, int]:
    """(degree bound, bound on the number of terms after expansion) of a tree.

    A power that is not expanded (a negative, fractional or eps-dependent exponent) counts
    as one term, and the number of terms of its base is appended to `bases`: the runner
    and the package expand each base on its own, so `check_limits` bounds their sum.

    Raises RequestError for an exponent beyond the limits.
    """
    if bases is None:
        bases = []
    kind = node[0]
    if kind == "int":
        return (0, 1)
    if kind in ("sym", "idx"):
        return (1, 1)
    if kind == "add":
        shapes = [_shape(child, bases) for child in node[1]]
        return (max(s[0] for s in shapes), min(MAX_TERMS + 1, sum(s[1] for s in shapes)))
    if kind == "mul":
        degree, terms = 0, 1
        for child in node[1]:
            d, t = _shape(child, bases)
            degree += d
            terms = min(MAX_TERMS + 1, terms * t)
        return (degree, terms)
    if kind == "pow":
        base_degree, base_terms = _shape(node[1], bases)
        exponent = constant(node[2])
        if exponent is not None:
            if abs(exponent) > MAX_EXPONENT or exponent.denominator > MAX_EXPONENT_DENOMINATOR:
                raise RequestError(
                    "exponent_too_large",
                    "a numeric exponent is outside the range of %d (denominator at most %d)"
                    % (MAX_EXPONENT, MAX_EXPONENT_DENOMINATOR),
                )
            if constant(node[1]) is None and exponent.denominator == 1 and exponent > 0:
                power = exponent.numerator
                return (base_degree * power, _multiset(base_terms, power))
            # a negative or fractional power is not expanded: it counts as one term
            bases.append(base_terms)
            return (base_degree * max(1, abs(exponent.numerator)), 1)
        linear = eps_linear(node[2])
        if linear is None:
            raise RequestError(
                "bad_exponent",
                "an exponent must be a number or of the form a + b*eps with numbers a and b",
            )
        if max(abs(linear[0]), abs(linear[1])) > MAX_EPS_COEFFICIENT:
            raise RequestError("exponent_too_large", "a coefficient of an exponent a + b*eps is larger than %d" % MAX_EPS_COEFFICIENT)
        bases.append(base_terms)
        return (base_degree, 1)  # a power with eps in the exponent is never expanded
    raise RequestError("internal", "unknown node %r" % (kind,))


def check_limits(tree: Node) -> None:
    """Apply the limits on constants, exponents, degree and number of terms to a tree."""
    constant(tree)  # raises on a division by zero or an oversized constant, anywhere a constant subtree sits
    _walk_constants(tree)
    bases: List[int] = []
    degree, terms = _shape(tree, bases)
    if degree > MAX_DEGREE:
        raise RequestError("degree_too_large", "the expression has a degree above %d" % MAX_DEGREE)
    if terms > MAX_TERMS or sum(bases) > MAX_TERMS:
        raise RequestError("too_many_terms", "the expression, or the bases of its powers together, expand to more than %d terms" % MAX_TERMS)


def _walk_constants(node: Node) -> None:
    """Evaluate every constant subtree, so that the bounds of `constant` apply to each."""
    kind = node[0]
    if kind in ("add", "mul"):
        for child in node[1]:
            if constant(child) is None:
                _walk_constants(child)
    elif kind == "pow":
        for child in (node[1], node[2]):
            if constant(child) is None:
                _walk_constants(child)
        base = constant(node[1])
        exponent = constant(node[2])
        if base is not None and base == 0 and exponent is not None and exponent < 0:
            raise RequestError("division_by_zero", "the expression divides by zero")


def rename(node: Node, mapping: Dict[str, str]) -> Node:
    """A copy of the tree with plain names replaced according to the mapping."""
    kind = node[0]
    if kind == "sym":
        return ["sym", mapping.get(node[1], node[1])]
    if kind in ("int", "idx"):
        return list(node)
    if kind in ("add", "mul"):
        return [kind, [rename(child, mapping) for child in node[1]]]
    if kind == "pow":
        return ["pow", rename(node[1], mapping), rename(node[2], mapping)]
    raise RequestError("internal", "unknown node %r" % (kind,))


def to_text(node: Node, mapping: Optional[Dict[str, str]] = None) -> str:
    """Wolfram InputForm text of a tree, for display.  Never sent to a kernel as code."""
    mapping = mapping or {}
    kind = node[0]
    if kind == "int":
        return node[1]
    if kind == "sym":
        return mapping.get(node[1], node[1])
    if kind == "idx":
        return "%s[%d]" % (node[1], node[2])
    if kind == "add":
        return "(" + " + ".join(to_text(child, mapping) for child in node[1]) + ")"
    if kind == "mul":
        return "(" + "*".join(to_text(child, mapping) for child in node[1]) + ")"
    if kind == "pow":
        return "(%s)^(%s)" % (to_text(node[1], mapping), to_text(node[2], mapping))
    raise RequestError("internal", "unknown node %r" % (kind,))
