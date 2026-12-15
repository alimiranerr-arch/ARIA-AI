import unittest

from aria.patch_preview import build_patch_preview


class PatchPreviewTests(unittest.TestCase):
    def test_previews_candidate_patch_and_test_plan(self):
        files = {"app.py": "def value():\n    return 1\n"}
        candidate = {"app.py": "def value():\n    return 2\n"}
        before = dict(files)
        result = build_patch_preview(files, candidate)

        self.assertEqual(result["status"], "candidate_changes_ready_for_review")
        self.assertEqual(result["changed_files"], ["app.py"])
        self.assertIn("-    return 1", result["diffs"]["app.py"])
        self.assertIn("+    return 2", result["diffs"]["app.py"])
        self.assertEqual(result["test_plan"]["changed_python_files"], ["app.py"])
        self.assertFalse(result["files_modified"])
        self.assertFalse(result["tests_executed"])
        self.assertFalse(result["patch_applied"])
        self.assertFalse(result["commit_created"])
        self.assertEqual(files, before)

    def test_marks_syntax_error_candidate_as_high_risk(self):
        result = build_patch_preview({}, {"bad.py": "def broken(:\n"})
        self.assertEqual(result["risk_level"], "high")
        self.assertEqual(result["test_plan"]["files_requiring_syntax_fixes"], ["bad.py"])

    def test_reports_no_op_candidate(self):
        source = "value = 1\n"
        result = build_patch_preview({"app.py": source}, {"app.py": source})
        self.assertEqual(result["status"], "no_effective_changes")
        self.assertEqual(result["changed_files"], [])
        self.assertEqual(result["risk_level"], "none")

    def test_non_python_patch_still_gets_diff(self):
        result = build_patch_preview({}, {"app.ts": "export const value = 2;\n"})
        self.assertEqual(result["changed_files"], ["app.ts"])
        self.assertIn("app.ts", result["diffs"])
        self.assertEqual(result["test_plan"]["files_without_python_tests"], ["app.ts"])


if __name__ == "__main__":
    unittest.main()
