import unittest

from aria.code_intelligence import (
    CodeIntelligenceError, analyze_source, build_review_report, create_task,
)


class CodeIntelligenceTests(unittest.TestCase):
    def test_python_valid_source_and_metrics(self):
        result = analyze_source("Python", "def add(a, b):\n    return a + b\n")
        self.assertTrue(result.valid_syntax)
        self.assertEqual(result.metrics["functions"], 1)

    def test_python_syntax_error_is_reported(self):
        result = analyze_source("Python", "def broken(:\n    pass")
        self.assertFalse(result.valid_syntax)
        self.assertEqual(result.diagnostics[0].code, "PY_SYNTAX")

    def test_dynamic_python_code_is_flagged_not_executed(self):
        result = analyze_source("Python", "value = eval(user_text)")
        self.assertTrue(result.valid_syntax)
        self.assertIn("PY_DYNAMIC_CODE", [item.code for item in result.diagnostics])

    def test_javascript_balanced_delimiters(self):
        result = analyze_source("JavaScript", "function add(a, b) { return a + b; }")
        self.assertIsNone(result.valid_syntax)
        self.assertEqual(result.metrics["delimiter_balance_valid"], 1)

    def test_javascript_unbalanced_delimiter(self):
        result = analyze_source("JavaScript", "function add(a, b) { return a + b;")
        self.assertIsNone(result.valid_syntax)
        self.assertEqual(result.metrics["delimiter_balance_valid"], 0)

    def test_unsupported_language_is_explicit(self):
        with self.assertRaises(CodeIntelligenceError):
            analyze_source("Rust", "fn main() {}")

    def test_source_size_is_bounded(self):
        with self.assertRaises(CodeIntelligenceError):
            analyze_source("Python", "x = 1\n" * 40_000)

    def test_task_requires_acceptance_criteria(self):
        with self.assertRaises(CodeIntelligenceError):
            create_task({"task_id": "x", "language": "Python", "prompt": "Build it",
                         "requirements": ["works"], "acceptance_criteria": []})

    def test_review_never_fabricates_percentage(self):
        analysis = analyze_source("Python", "print('hello')")
        keys = (
            "language_specification_coverage", "idiomatic_code_quality",
            "error_handling_and_edge_cases", "testing_and_debugging",
            "documentation_and_maintainability",
        )
        report = build_review_report(analysis, {key: True for key in keys})
        self.assertTrue(report["ready_for_human_professional_review"])
        self.assertIsNone(report["score_percent"])

    def test_missing_review_evidence_blocks_readiness(self):
        analysis = analyze_source("Python", "print('hello')")
        report = build_review_report(analysis, {
            "language_specification_coverage": True,
            "idiomatic_code_quality": False,
            "error_handling_and_edge_cases": True,
            "testing_and_debugging": True,
            "documentation_and_maintainability": True,
        })
        self.assertFalse(report["ready_for_human_professional_review"])


if __name__ == "__main__":
    unittest.main()
