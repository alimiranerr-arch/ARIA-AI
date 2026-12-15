import unittest

from aria.test_result_analyzer import analyze_pytest_output


class PytestOutputAnalyzerTests(unittest.TestCase):
    def test_parses_passed_and_failed_summary(self):
        output = """FAILED tests/test_math.py::test_add - AssertionError: assert 3 == 4
=========================== 1 failed, 4 passed in 0.12s ===========================
"""
        result = analyze_pytest_output(output)
        self.assertEqual(result["status"], "failures_detected")
        self.assertEqual(result["counts"]["failed"], 1)
        self.assertEqual(result["counts"]["passed"], 4)
        self.assertEqual(result["failures"][0]["node_id"], "tests/test_math.py::test_add")
        self.assertTrue(result["failures"][0]["suggested_steps"])

    def test_parses_collection_errors(self):
        output = """ERROR tests/test_app.py::test_app - ModuleNotFoundError: No module named 'missing'
=========================== 1 error in 0.03s ===========================
"""
        result = analyze_pytest_output(output)
        self.assertEqual(result["status"], "failures_detected")
        self.assertEqual(result["counts"]["errors"], 1)
        self.assertEqual(len(result["collection_or_setup_errors"]), 1)

    def test_passed_summary_has_no_failures(self):
        output = "=========================== 3 passed, 1 skipped in 0.20s ==========================="
        result = analyze_pytest_output(output)
        self.assertEqual(result["status"], "no_failures_reported")
        self.assertEqual(result["counts"]["passed"], 3)
        self.assertEqual(result["counts"]["skipped"], 1)
        self.assertEqual(result["failures"], [])

    def test_incomplete_output_is_reported(self):
        result = analyze_pytest_output("collecting tests...\n")
        self.assertEqual(result["status"], "unrecognized_or_incomplete_output")

    def test_rejects_non_string_input(self):
        with self.assertRaises(TypeError):
            analyze_pytest_output(None)


if __name__ == "__main__":
    unittest.main()
