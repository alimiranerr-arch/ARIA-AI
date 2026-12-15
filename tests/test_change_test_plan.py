import unittest

from aria.change_test_plan import build_change_test_plan


class ChangeTestPlanTests(unittest.TestCase):
    def test_generates_reviewable_tests_for_changed_python_file(self):
        files = {"app.py": "def total(value):\n    return value + 1\n"}
        proposed = {"app.py": "def total(value):\n    if value < 0:\n        raise ValueError()\n    return value + 1\n"}
        result = build_change_test_plan(files, proposed)

        self.assertEqual(result["changed_python_files"], ["app.py"])
        self.assertEqual(result["summary"]["python_files"], 1)
        self.assertGreaterEqual(result["summary"]["proposed_test_cases"], 1)
        self.assertIn("test_total_", result["file_plans"][0]["generated_code"])
        self.assertTrue(result["preview_only"])
        self.assertFalse(result["execution_performed"])
        self.assertFalse(result["files_modified"])

    def test_reports_python_syntax_errors(self):
        result = build_change_test_plan({}, {"broken.py": "def unfinished(:\n"})
        self.assertEqual(result["files_requiring_syntax_fixes"], ["broken.py"])
        self.assertEqual(result["file_plans"][0]["status"], "syntax_error")
        self.assertEqual(result["summary"]["proposed_test_cases"], 0)

    def test_non_python_changes_are_listed_without_python_scaffolds(self):
        result = build_change_test_plan({}, {"app.ts": "export const value = 1;\n"})
        self.assertEqual(result["changed_python_files"], [])
        self.assertEqual(result["files_without_python_tests"], ["app.ts"])
        self.assertEqual(result["file_plans"], [])

    def test_unchanged_python_proposal_is_not_tested(self):
        source = "def value():\n    return 1\n"
        result = build_change_test_plan({"app.py": source}, {"app.py": source})
        self.assertEqual(result["changed_python_files"], [])
        self.assertEqual(result["summary"]["proposed_test_cases"], 0)

    def test_does_not_mutate_input_mappings(self):
        files = {"app.py": "value = 1\n"}
        proposed = {"app.py": "value = 2\n"}
        before_files = dict(files)
        before_proposed = dict(proposed)
        build_change_test_plan(files, proposed)
        self.assertEqual(files, before_files)
        self.assertEqual(proposed, before_proposed)


if __name__ == "__main__":
    unittest.main()
