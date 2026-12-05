"""Safe local SymPy math tools for the LangGraph agent."""
from __future__ import annotations

import sympy
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

_TRANSFORMATIONS = standard_transformations + (
    implicit_multiplication_application,
    convert_xor,
)

_SAFE_LOCAL_DICT: dict[str, object] = {
    "x": sympy.Symbol("x"),
    "y": sympy.Symbol("y"),
    "z": sympy.Symbol("z"),
    "t": sympy.Symbol("t"),
    "n": sympy.Symbol("n"),
    "diff": sympy.diff,
    "integrate": sympy.integrate,
    "limit": sympy.limit,
    "solve": sympy.solve,
    "simplify": sympy.simplify,
    "expand": sympy.expand,
    "factor": sympy.factor,
    "sqrt": sympy.sqrt,
    "sin": sympy.sin,
    "cos": sympy.cos,
    "tan": sympy.tan,
    "log": sympy.log,
    "ln": sympy.log,
    "exp": sympy.exp,
    "pi": sympy.pi,
    "E": sympy.E,
    "Rational": sympy.Rational,
    "oo": sympy.oo,
}

_SAFE_GLOBAL_DICT: dict[str, object] = {
    "__builtins__": {},
    "Integer": sympy.Integer,
    "Float": sympy.Float,
    "Symbol": sympy.Symbol,
    "factorial": sympy.factorial,
}


def safe_evaluate_math(expression: str) -> str:
    """Safely parse and evaluate a mathematical expression with SymPy.

    Rejects empty or dunder-containing inputs before parsing, restricts
    evaluation to an explicit whitelist of SymPy symbols and functions, and
    returns a formatted error string instead of raising on invalid math.
    """
    if not isinstance(expression, str) or not expression.strip():
        return "Math evaluation error: empty expression"

    if "__" in expression:
        return "Math evaluation error: disallowed expression"

    try:
        result = parse_expr(
            expression.strip(),
            local_dict=dict(_SAFE_LOCAL_DICT),
            global_dict=dict(_SAFE_GLOBAL_DICT),
            transformations=_TRANSFORMATIONS,
            evaluate=True,
        )
    except Exception as exc:
        return f"Math evaluation error: {exc}"

    if (
        result is sympy.zoo
        or result is sympy.nan
        or (isinstance(result, sympy.Basic) and result.has(sympy.zoo, sympy.nan))
    ):
        return "Math evaluation error: undefined or division by zero"

    return str(result)
