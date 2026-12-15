import unittest

from aria.fix_advisor import build_fix_advisor_report


class FixAdvisorTests(unittest.TestCase):
    def test_prioritizes_syntax_errors_above_assertions(self):
        output = """FAILED tests/test_a.py::test_assert - AssertionError: mismatch
ERROR tests/test_b.py::test_import - SyntaxError: invalid syntax
=========================== 1 failed, 1 error in 0.10s ===========================
"""
        result = build_fix_advisor_report(output)
        self.assertEqual(result["repair_items"][0]["error_type"], "SyntaxError")
        self.assertEqual(result["repair_items"][0]["priority_label"], "critical")
        self.assertEqual(result["summary"]["repair_items"], 2)
        self.assertTrue(result["summary"]["manual_review_required"])

    def test_marks_import_errors_as_high_priority(self):
        output = """ERROR tests/test_app.py::test_app - ModuleNotFoundError: missing
=========================== 1 error in 0.01s ===========================
"""
        result = build_fix_advisor_report(output)
        self.assertEqual(result["repair_items"][0]["priority_label"], "high")
        self.assertIsNone(result["repair_items"][0]["automatic_patch"])

    def test_no_failures_produces_no_repair_items(self):
        output = "=========================== 2 passed in 0.02s ==========================="
        result = build_fix_advisor_report(output)
        self.assertEqual(result["repair_items"], [])
        self.assertFalse(result["summary"]["manual_review_required"])

    def test_never_executes_or_modifies_source(self):
        output = "FAILED tests/test_x.py::test_x - TypeError: bad input"
        result = build_fix_advisor_report(output)
        self.assertFalse(result["source_modified"])
        self.assertFalse(result["code_executed"])
        self.assertFalse(result["automatic_patch_applied"])


if __name__ == "__main__":
    unittest.main()
