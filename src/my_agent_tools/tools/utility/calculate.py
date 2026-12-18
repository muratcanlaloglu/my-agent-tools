"""Safe AST-based mathematical expression evaluator tool."""

from __future__ import annotations

import ast
import math
import operator
from collections.abc import Callable
from typing import Any

from my_agent_tools.core.base import Tool
from my_agent_tools.core.exceptions import ToolExecutionError
from my_agent_tools.tools.utility.models import CalculateInput, CalculateOutput

CALCULATE_DESCRIPTION = (
    "Safely evaluate a mathematical expression with arithmetic operators and standard math "
    "functions (sqrt, sin, cos, tan, log, log10, exp, pow, abs, round, floor, ceil, "
    "factorial, gcd, lcm, min, max) and constants (pi, e, tau)."
)

_MAX_AST_NODES = 200
_MAX_EXPONENT = 1000
_MAX_FACTORIAL = 1000


def _safe_pow(base: int | float, exp: int | float) -> int | float:
    if abs(exp) > _MAX_EXPONENT:
        raise ToolExecutionError(
            f"Exponent {exp} exceeds maximum allowed magnitude ({_MAX_EXPONENT}).",
            tool_name="calculate",
        )
    return base**exp


def _safe_factorial(value: int | float) -> int:
    if isinstance(value, float) and not value.is_integer():
        raise ToolExecutionError(
            "factorial() requires a non-negative integer.",
            tool_name="calculate",
        )
    n = int(value)
    if n < 0 or n > _MAX_FACTORIAL:
        raise ToolExecutionError(
            f"factorial() argument must be between 0 and {_MAX_FACTORIAL}.",
            tool_name="calculate",
        )
    return math.factorial(n)


def _safe_int_math(func: Callable[..., int], name: str) -> Callable[..., int]:
    def _wrapper(*args: int | float) -> int:
        int_args: list[int] = []
        for arg in args:
            if isinstance(arg, float) and not arg.is_integer():
                raise ToolExecutionError(
                    f"{name}() requires integer arguments.",
                    tool_name="calculate",
                )
            int_args.append(int(arg))
        return func(*int_args)

    return _wrapper


_BINARY_OPS: dict[type[ast.operator], Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: _safe_pow,
}

_UNARY_OPS: dict[type[ast.unaryop], Callable[[Any], Any]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
}

_FUNCTIONS: dict[str, Callable[..., int | float]] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "pow": _safe_pow,
    "sqrt": math.sqrt,
    "cbrt": math.cbrt,
    "exp": math.exp,
    "log": math.log,
    "log2": math.log2,
    "log10": math.log10,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "atan2": math.atan2,
    "degrees": math.degrees,
    "radians": math.radians,
    "floor": math.floor,
    "ceil": math.ceil,
    "factorial": _safe_factorial,
    "gcd": _safe_int_math(math.gcd, "gcd"),
    "lcm": _safe_int_math(math.lcm, "lcm"),
}


def calculate(expression: str) -> CalculateOutput:
    """Safely evaluate a mathematical expression and return structured output."""
    params = CalculateInput(expression=expression)
    return _execute_calculate(params)


def _execute_calculate(params: CalculateInput) -> CalculateOutput:
    try:
        tree = ast.parse(params.expression, mode="eval")
    except SyntaxError as exc:
        raise ToolExecutionError(
            f"Invalid mathematical expression {params.expression!r}: {exc.msg}",
            tool_name="calculate",
        ) from exc

    node_count = sum(1 for _ in ast.walk(tree))
    if node_count > _MAX_AST_NODES:
        raise ToolExecutionError(
            f"Expression is too complex ({node_count} AST nodes; max {_MAX_AST_NODES}).",
            tool_name="calculate",
        )

    try:
        raw_value = _eval_node(tree.body)
    except ToolExecutionError:
        raise
    except ZeroDivisionError as exc:
        raise ToolExecutionError("Division by zero.", tool_name="calculate") from exc
    except (ValueError, OverflowError, TypeError) as exc:
        raise ToolExecutionError(
            f"Calculation error for {params.expression!r}: {exc}",
            tool_name="calculate",
        ) from exc

    if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
        raise ToolExecutionError(
            f"Expression did not evaluate to a real number: {raw_value!r}",
            tool_name="calculate",
        )

    if isinstance(raw_value, float) and (math.isnan(raw_value) or math.isinf(raw_value)):
        raise ToolExecutionError(
            f"Expression evaluated to non-finite value: {raw_value}",
            tool_name="calculate",
        )

    result: int | float = (
        int(raw_value) if isinstance(raw_value, float) and raw_value.is_integer() else raw_value
    )
    formatted = str(result) if isinstance(result, int) else f"{result:.12g}"

    return CalculateOutput(
        expression=params.expression,
        result=result,
        formatted=formatted,
    )


def _eval_node(node: ast.AST) -> int | float:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ToolExecutionError(
                f"Unsupported constant in expression: {node.value!r}",
                tool_name="calculate",
            )
        return node.value

    if isinstance(node, ast.Name):
        if node.id in _CONSTANTS:
            return _CONSTANTS[node.id]
        available = ", ".join(sorted(_CONSTANTS))
        raise ToolExecutionError(
            f"Unknown identifier {node.id!r}. Available constants: {available}.",
            tool_name="calculate",
        )

    if isinstance(node, ast.UnaryOp):
        op_func = _UNARY_OPS.get(type(node.op))
        if op_func is None:
            raise ToolExecutionError(
                f"Unsupported unary operator: {type(node.op).__name__}",
                tool_name="calculate",
            )
        return op_func(_eval_node(node.operand))

    if isinstance(node, ast.BinOp):
        op_func = _BINARY_OPS.get(type(node.op))
        if op_func is None:
            hint = " Use '**' for exponentiation." if isinstance(node.op, ast.BitXor) else ""
            raise ToolExecutionError(
                f"Unsupported operator: {type(node.op).__name__}.{hint}",
                tool_name="calculate",
            )
        return op_func(_eval_node(node.left), _eval_node(node.right))

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.keywords:
            raise ToolExecutionError(
                "Only simple math function calls with positional arguments are supported.",
                tool_name="calculate",
            )
        func = _FUNCTIONS.get(node.func.id)
        if func is None:
            raise ToolExecutionError(
                f"Unsupported function {node.func.id!r}.",
                tool_name="calculate",
            )
        args = [_eval_node(arg) for arg in node.args]
        return func(*args)

    raise ToolExecutionError(
        f"Unsupported expression syntax: {type(node).__name__}",
        tool_name="calculate",
    )


def create_calculate_tool() -> Tool[CalculateInput, CalculateOutput]:
    """Create a `calculate` Tool instance."""
    return Tool(
        name="calculate",
        description=CALCULATE_DESCRIPTION,
        input_model=CalculateInput,
        output_model=CalculateOutput,
        handler=_execute_calculate,
        tags=("utility", "math"),
    )


calculate_tool = create_calculate_tool()
