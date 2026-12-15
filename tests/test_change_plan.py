import unittest

from aria.change_plan import build_change_plan


class ChangePlanTests(unittest.TestCase):
    def test_previews_diff_impact_and_health_without_mutating_inputs(self):
        files = {
            "app.py": "import helpers\n",
            "helpers.py": "def value():\n    return 1\n",
        }
        proposed = {"helpers.py": "def value():\n    return 2\n"}
        original_snapshot = dict(files)
        result = build_change_plan(files, proposed)

        self.assertEqual(result["changed_files"], ["helpers.py"])
        self.assertIn("-    return 1", result["diffs"]["helpers.py"])
        self.assertIn("+    return 2", result["diffs"]["helpers.py"])
        self.assertEqual(result["impact"]["affected_files"], ["app.py"])
        self.assertTrue(result["preview_only"])
        self.assertFalse(result["files_modified"])
        self.assertFalse(result["execution_performed"])
        self.assertEqual(files, original_snapshot)
        self.assertEqual(proposed["helpers.py"], "def value():\n    return 2\n")

    def test_new_file_is_shown_as_addition(self):
        result = build_change_plan({}, {"new_module.py": "value = 1\n"})
        self.assertEqual(result["changed_files"], ["new_module.py"])
        self.assertIn("--- /dev/null", result["diffs"]["new_module.py"])
        self.assertEqual(result["health_after"]["file_count"], 1)

    def test_unchanged_proposal_is_not_reported_as_change(self):
        result = build_change_plan({"main.py": "value = 1\n"}, {"main.py": "value = 1\n"})
        self.assertEqual(result["changed_files"], [])
        self.assertEqual(result["unchanged_proposals"], ["main.py"])
        self.assertEqual(result["diffs"], {})
        self.assertEqual(result["impact"]["affected_files"], [])

    def test_reports_new_static_issues_in_proposal(self):
        result = build_change_plan(
            {"main.py": "value = 1\n"},
            {"main.py": "value = eval('1')\n"},
        )
        self.assertTrue(any(issue["kind"] == "code_review" for issue in result["new_issues"]))

    def test_rejects_invalid_inputs(self):
        with self.assertRaises(TypeError):
            build_change_plan([], {})
        with self.assertRaises(TypeError):
            build_change_plan({}, {"main.py": None})
        with self.assertRaises(ValueError):
            build_change_plan({}, {"": "value = 1"})


if __name__ == "__main__":
    unittest.main()
