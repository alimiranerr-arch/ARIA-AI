"""Check arithmetic equalities that can be safely parsed from worked solutions.

Only simple numeric expressions are evaluated. Equations containing variables,
units, prose, powers, percentages, or unsupported notation are skipped.
A passing report is not proof that the word problem or full solution is correct.
"""
import argparse
import ast
import json
import math
import re
from pathlib import Path

TOKEN_RE = re.compile(
    r"\d{1,3}(?:[ .]\d{3})+(?:,\d+)?|\d+(?:[,.]\d+)?|[()+\-*/]"
)


def _number(value: str) -> str:
    value = value.replace(" ", "")
    if "," in value and "." in value:
        return value.replace(".", "").replace(",", ".")
    if "," in value:
        return value.replace(",", ".")
    if "." in value and re.fullmatch(r"\d{1,3}(?:\.\d{3})+", value):
        return value.replace(".", "")
    return value


def _expression_tokens(text: str, *, from_end: bool) -> str | None:
    text = text.replace("×", "*").replace("÷", "/").replace("−", "-").replace("·", "*")
    matches = list(TOKEN_RE.finditer(text))
    if not matches:
        return None
    selected = []
    if from_end:
        end = len(text)
        for match in reversed(matches):
            if text[match.end():end].strip():
                break
            selected.append(match.group())
            end = match.start()
        selected.reverse()
    else:
        start = 0
        for match in matches:
            if text[start:match.start()].strip():
                break
            selected.append(match.group())
            start = match.end()
    if not selected:
        return None
    boundary = end if from_end else start
    if from_end and text[:boundary].strip():
        return None
    if not from_end and boundary < len(text) and text[boundary] in "²³⁴⁵⁶⁷⁸⁹":
        return None
    if from_end and boundary > 0 and text[boundary - 1] in "²³⁴⁵⁶⁷⁸⁹":
        return None
    if not from_end and boundary < len(text) and (text[boundary].isalnum() or text[boundary] == "_"):
        return None
    if from_end and boundary > 0 and (text[boundary - 1].isalnum() or text[boundary - 1] == "_"):
        return None
    return "".join(selected)


def _evaluate(expression: str) -> float:
    tokens = list(TOKEN_RE.finditer(expression))
    normalized = []
    cursor = 0
    for match in tokens:
        if expression[cursor:match.start()].strip():
            raise ValueError("unsupported expression")
        token = match.group()
        normalized.append(_number(token) if token[0].isdigit() else token)
        cursor = match.end()
    if expression[cursor:].strip():
        raise ValueError("unsupported expression")
    tree = ast.parse("".join(normalized), mode="eval")

    def visit(node):
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp) and type(node.op) in (ast.Add, ast.Sub, ast.Mult, ast.Div):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            return left / right
        raise ValueError("unsupported expression")

    return float(visit(tree))


def inspect_steps(path: Path) -> dict:
    checked = 0
    passed = 0
    mismatches = []
    skipped = 0
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        for sentence in re.split(r"[\n;]", str(row["solution"])):
            if "=" not in sentence:
                continue
            pieces = sentence.split("=")
            for left, right in zip(pieces, pieces[1:]):
                # A colon between digits is a clock separator, not a label.
                left = re.split(r"(?<!\\d):(?!\\d)", left)[-1]
                lhs = _expression_tokens(left, from_end=True)
                rhs = _expression_tokens(right, from_end=False)
                if lhs is None or rhs is None:
                    skipped += 1
                    continue
                try:
                    actual, stated = _evaluate(lhs), _evaluate(rhs)
                    checked += 1
                    if math.isclose(actual, stated, rel_tol=1e-9, abs_tol=1e-9):
                        passed += 1
                    else:
                        mismatches.append({
                            "line": line_number,
                            "left_expression": lhs,
                            "right_expression": rhs,
                            "left_value": actual,
                            "right_value": stated,
                        })
                except (SyntaxError, ValueError, ZeroDivisionError, OverflowError):
                    skipped += 1
    return {
        "arithmetic_equalities_checked": checked,
        "arithmetic_equalities_matched": passed,
        "arithmetic_equalities_mismatched": mismatches,
        "unparsed_or_unsupported_equalities": skipped,
        "human_math_review_required": True,
        "training_approval": False,
        "warning": (
            "This checks only parseable numeric equalities in solution text. "
            "It does not validate the question, variable algebra, units, "
            "reasoning completeness, or whether the final answer solves the problem."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--report", type=Path, default=Path("math-step-check.json"))
    args = parser.parse_args()
    if not args.input.is_file():
        raise SystemExit(f"Dataset file not found: {args.input}")
    report = inspect_steps(args.input)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("Human mathematical review is still required; no training approval granted.")


if __name__ == "__main__":
    main()
