"""Safe arithmetic evaluator for computed fields (no ``eval``/``exec``).

Grammar (EBNF)::

    expression = term , { ( "+" | "-" ) , term } ;
    term       = factor , { ( "*" | "/" ) , factor } ;
    factor     = ( "+" | "-" ) , factor | primary ;
    primary    = number
               | identifier
               | "round" , "(" , expression , "," , integer , ")"
               | "sum" , "(" , identifier , "." , identifier , ")"
               | "(" , expression , ")" ;
    identifier = ( letter | "_" ) , { letter | digit | "_" } ;
    number     = integer , [ "." , { digit } ] | "." , integer ;
    integer    = digit , { digit } ;
    digit      = "0" | "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9" ;

Whitespace between tokens is ignored. ``round`` and ``sum`` are function names
only when followed by "("; otherwise they are ordinary field names.

Evaluation rules:

* Arithmetic uses ``Decimal``; nothing is rounded unless ``round`` is used,
  which rounds half up to 0..10 decimal places.
* Division by zero yields ``Decimal(0)``.
* A field or child table that is not provided raises ``FormulaError``. A field
  that is present but empty (``None`` or ``""``) counts as 0.
* ``sum(table.field)`` reads ``children[table]``; an empty list sums to 0.
  Computed child fields must already be filled in by the caller.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, DecimalException, localcontext

MAX_LENGTH = 500
MAX_DEPTH = 50
MAX_ROUND_PLACES = 10

_TOKEN = re.compile(
    r"\s*(?:(?P<number>[0-9]+(?:\.[0-9]*)?|\.[0-9]+)"
    r"|(?P<ident>[^\W\d]\w*)"
    r"|(?P<op>[-+*/(),.]))"
)


class FormulaError(ValueError):
    """The formula is invalid or cannot be evaluated with the given data."""


@dataclass(frozen=True)
class Number:
    value: Decimal


@dataclass(frozen=True)
class FieldRef:
    name: str


@dataclass(frozen=True)
class ChildSum:
    table: str
    field: str


@dataclass(frozen=True)
class Negate:
    operand: "Node"


@dataclass(frozen=True)
class BinaryOp:
    op: str
    left: "Node"
    right: "Node"


@dataclass(frozen=True)
class Round:
    operand: "Node"
    places: int


Node = Number | FieldRef | ChildSum | Negate | BinaryOp | Round


def _tokenize(expr: str) -> list[tuple[str, str]]:
    tokens = []
    text = expr.rstrip()
    position = 0
    while position < len(text):
        match = _TOKEN.match(text, position)
        if match is None:
            bad = text[position:].lstrip()[0]
            raise FormulaError(f"unexpected character {bad!r}")
        tokens.append((match.lastgroup, match.group(match.lastgroup)))
        position = match.end()
    return tokens


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]]):
        self.tokens = tokens
        self.index = 0
        self.depth = 0

    def peek(self) -> str | None:
        return self.tokens[self.index][1] if self.index < len(self.tokens) else None

    def take(self, kind: str | None = None) -> str:
        if self.index >= len(self.tokens):
            raise FormulaError("unexpected end of formula")
        token_kind, value = self.tokens[self.index]
        if kind is not None and token_kind != kind:
            raise FormulaError(f"expected {kind}, got {value!r}")
        self.index += 1
        return value

    def expect(self, symbol: str) -> None:
        value = self.take()
        if value != symbol:
            raise FormulaError(f"expected {symbol!r}, got {value!r}")

    def expression(self) -> Node:
        node = self.term()
        while self.peek() in ("+", "-"):
            node = BinaryOp(self.take(), node, self.term())
        return node

    def term(self) -> Node:
        node = self.factor()
        while self.peek() in ("*", "/"):
            node = BinaryOp(self.take(), node, self.factor())
        return node

    def factor(self) -> Node:
        # Every recursive path goes through here, so this bounds the nesting.
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise FormulaError("formula is nested too deeply")
        if self.peek() in ("+", "-"):
            sign = self.take()
            operand = self.factor()
            node = Negate(operand) if sign == "-" else operand
        else:
            node = self.primary()
        self.depth -= 1
        return node

    def primary(self) -> Node:
        if self.peek() == "(":
            self.take()
            node = self.expression()
            self.expect(")")
            return node
        value = self.take()
        kind = self.tokens[self.index - 1][0]
        if kind == "number":
            return Number(Decimal(value))
        if kind != "ident":
            raise FormulaError(f"unexpected {value!r}")
        if self.peek() != "(":
            return FieldRef(value)
        if value == "round":
            return self.round_call()
        if value == "sum":
            return self.sum_call()
        raise FormulaError(f"unknown function {value!r}")

    def round_call(self) -> Node:
        self.expect("(")
        operand = self.expression()
        self.expect(",")
        places = self.take("number")
        if "." in places or int(places) > MAX_ROUND_PLACES:
            raise FormulaError(f"round places must be an integer from 0 to {MAX_ROUND_PLACES}")
        self.expect(")")
        return Round(operand, int(places))

    def sum_call(self) -> Node:
        self.expect("(")
        table = self.take("ident")
        self.expect(".")
        field = self.take("ident")
        self.expect(")")
        return ChildSum(table, field)


def parse(expr: str) -> Node:
    """Parse a formula into an AST. Raises ``FormulaError`` if it is invalid."""
    if len(expr) > MAX_LENGTH:
        raise FormulaError(f"formula is longer than {MAX_LENGTH} characters")
    parser = _Parser(_tokenize(expr))
    node = parser.expression()
    if parser.peek() is not None:
        raise FormulaError(f"unexpected {parser.peek()!r}")
    return node


def _lookup(row: Mapping, key: str, name: str) -> Decimal:
    if key not in row:
        raise FormulaError(f"unknown field {name!r}")
    value = row[key]
    if value is None or value == "":
        return Decimal(0)
    if not isinstance(value, bool):
        try:
            number = Decimal(str(value))
        except DecimalException:
            pass
        else:
            if number.is_finite():
                return number
    # The value itself is left out of the message: it may be user data.
    raise FormulaError(f"field {name!r} is not a number")


def _evaluate(node: Node, row: Mapping, children: Mapping) -> Decimal:
    match node:
        case Number(value):
            return value
        case FieldRef(name):
            return _lookup(row, name, name)
        case ChildSum(table, field):
            if table not in children:
                raise FormulaError(f"unknown child table {table!r}")
            name = f"{table}.{field}"
            return sum((_lookup(child, field, name) for child in children[table]), Decimal(0))
        case Negate(operand):
            return -_evaluate(operand, row, children)
        case Round(operand, places):
            value = _evaluate(operand, row, children)
            return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
        case BinaryOp(op, left, right):
            a = _evaluate(left, row, children)
            b = _evaluate(right, row, children)
            if op == "+":
                return a + b
            if op == "-":
                return a - b
            if op == "*":
                return a * b
            return a / b if b else Decimal(0)
    raise FormulaError("invalid syntax tree")


def evaluate(ast: Node, row: dict, children: dict[str, list[dict]] | None = None) -> Decimal:
    """Evaluate a parsed formula against a row and its child table rows."""
    try:
        with localcontext() as context:
            context.prec = 28
            return _evaluate(ast, row, children or {})
    except DecimalException as error:
        raise FormulaError("numeric result is out of range") from error


def fields_referenced(expr: str) -> set[str]:
    """Return the names a formula reads: ``field`` or ``child_table.field``."""
    found: set[str] = set()
    pending = [parse(expr)]
    while pending:
        match pending.pop():
            case FieldRef(name):
                found.add(name)
            case ChildSum(table, field):
                found.add(f"{table}.{field}")
            case Negate(operand) | Round(operand, _):
                pending.append(operand)
            case BinaryOp(_, left, right):
                pending += [left, right]
    return found
