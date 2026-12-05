"""Tests for safe local SymPy math evaluation in services.agent_tools."""
from unittest.mock import patch

import pytest

from services.agent_tools import safe_evaluate_math


def test_safe_evaluate_math_differentiation():
    assert safe_evaluate_math("diff(x**3 + 2*x, x)") == "3*x**2 + 2"


def test_safe_evaluate_math_definite_integral():
    assert safe_evaluate_math("integrate(2*x, (x, 0, 3))") == "9"


def test_safe_evaluate_math_scientific_notation_numeric():
    result = safe_evaluate_math("2.5 * 6.022e23")
    assert not result.startswith("Math evaluation error:")
    assert float(result) == pytest.approx(1.5055e24)


def test_safe_evaluate_math_rejects_dunder_injection_without_execution():
    with patch("os.system") as mock_system:
        result = safe_evaluate_math("__import__('os').system('echo pwned')")

    assert result.startswith("Math evaluation error:")
    mock_system.assert_not_called()


def test_safe_evaluate_math_division_by_zero_and_malformed_syntax():
    div_zero = safe_evaluate_math("1 / 0")
    assert div_zero.startswith("Math evaluation error:")

    indeterminate = safe_evaluate_math("0 / 0")
    assert indeterminate.startswith("Math evaluation error:")

    malformed = safe_evaluate_math("((2+3")
    assert malformed.startswith("Math evaluation error:")

    empty = safe_evaluate_math("   ")
    assert empty.startswith("Math evaluation error:")


def test_safe_evaluate_math_implicit_multiplication_and_caret_xor():
    assert safe_evaluate_math("2x^2 + 3") == "2*x**2 + 3"
    assert safe_evaluate_math("limit(sin(x)/x, x, 0)") == "1"
    assert safe_evaluate_math("solve(x**2 - 4, x)") == "[-2, 2]"


def test_safe_evaluate_math_rejects_builtin_calls():
    result = safe_evaluate_math("eval('1+1')")
    assert result.startswith("Math evaluation error:")
