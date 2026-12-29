"""Safe arithmetic for "explore" blocks.

Packs come from strangers, so formulas are never passed to eval(). This is a
small recursive-descent parser; web/src/expr.ts implements the same grammar and
both are checked against packs/expr-vectors.json.

    expr   := term (('+' | '-') term)*
    term   := unary (('*' | '/') unary)*
    unary  := '-' unary | power
    power  := atom ('^' unary)?          right-associative; -2^2 is -4
    atom   := number | name | name '(' expr (',' expr)* ')' | '(' expr ')'
"""
import math
import re

FUNCTIONS = {
    "sqrt": (1, math.sqrt), "exp": (1, math.exp), "ln": (1, math.log),
    "log10": (1, math.log10), "sin": (1, math.sin), "cos": (1, math.cos),
    "abs": (1, abs), "min": (2, min), "max": (2, max),
}
CONSTANTS = {"pi": math.pi}
MAX_LENGTH = 300
MAX_DEPTH = 40
_TOKEN = re.compile(r"\s*(?:(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|([A-Za-z_]\w*)|([-+*/^(),]))", re.ASCII)


class ExprError(ValueError):
    pass


def _tokenize(source: str) -> list[tuple[str, str]]:
    if len(source) > MAX_LENGTH:
        raise ExprError("formula is too long")
    source = source.rstrip()
    tokens, pos = [], 0
    while pos < len(source):
        match = _TOKEN.match(source, pos)
        if not match:
            raise ExprError(f"unexpected character at position {pos + 1}")
        number, name, symbol = match.groups()
        tokens.append(("num", number) if number else ("name", name) if name else ("sym", symbol))
        pos = match.end()
    return tokens


def evaluate(source: str, variables: dict[str, float]) -> float:
    """Return the value, or raise ExprError for bad syntax or a non-finite result."""
    tokens = _tokenize(source)
    pos = depth = 0

    def peek(symbol: str) -> bool:
        return pos < len(tokens) and tokens[pos] == ("sym", symbol)

    def expect(symbol: str) -> None:
        nonlocal pos
        if not peek(symbol):
            raise ExprError(f"expected '{symbol}'")
        pos += 1

    def expr() -> float:
        nonlocal pos
        value = term()
        while peek("+") or peek("-"):
            op = tokens[pos][1]
            pos += 1
            right = term()
            value = value + right if op == "+" else value - right
        return value

    def term() -> float:
        nonlocal pos
        value = unary()
        while peek("*") or peek("/"):
            op = tokens[pos][1]
            pos += 1
            right = unary()
            value = value * right if op == "*" else value / right
        return value

    def unary() -> float:
        nonlocal pos, depth
        depth += 1
        if depth > MAX_DEPTH:
            raise ExprError("formula is nested too deeply")
        try:
            if peek("-"):
                pos += 1
                return -unary()
            base = atom()
            if peek("^"):
                pos += 1
                result = base ** unary()
                if isinstance(result, complex):
                    raise ExprError("result is not a real number")
                return result
            return base
        finally:
            depth -= 1

    def atom() -> float:
        nonlocal pos
        if pos >= len(tokens):
            raise ExprError("formula ends too early")
        kind, text = tokens[pos]
        pos += 1
        if kind == "num":
            return float(text)
        if kind == "name":
            if peek("("):
                if text not in FUNCTIONS:
                    raise ExprError(f"unknown function '{text}'")
                pos += 1
                args = [expr()]
                while peek(","):
                    pos += 1
                    args.append(expr())
                expect(")")
                arity, function = FUNCTIONS[text]
                if len(args) != arity:
                    raise ExprError(f"{text}() takes {arity} argument(s)")
                return function(*args)
            if text in variables:
                return float(variables[text])
            if text in CONSTANTS:
                return CONSTANTS[text]
            raise ExprError(f"unknown name '{text}'")
        if text == "(":
            value = expr()
            expect(")")
            return value
        raise ExprError(f"unexpected '{text}'")

    try:
        value = expr()
    except (ZeroDivisionError, OverflowError) as error:
        raise ExprError("result is not a finite number") from error
    except ExprError:
        raise
    except ValueError as error:  # math domain error, e.g. sqrt(-1)
        raise ExprError("result is not a real number") from error
    if pos != len(tokens):
        raise ExprError(f"unexpected '{tokens[pos][1]}'")
    if not math.isfinite(value):
        raise ExprError("result is not a finite number")
    return value
