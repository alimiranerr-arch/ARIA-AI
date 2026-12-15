import unittest

from aria.change_impact import analyze_change_impact


class ChangeImpactTests(unittest.TestCase):
    def test_finds_direct_and_transitive_dependents(self):
        files = {
            "app.py": "import services\n",
            "services.py": "import helpers\n",
            "helpers.py": "value = 1\n",
            "unrelated.py": "value = 2\n",
        }
        result = analyze_change_impact(files, ["helpers.py"])
        self.assertEqual(result["per_changed_file"]["helpers.py"]["direct_dependents"], ["services.py"])
        self.assertEqual(result["per_changed_file"]["helpers.py"]["transitive_dependents"], ["app.py"])
        self.assertEqual(result["affected_files"], ["app.py", "services.py"])
        self.assertFalse(result["execution_performed"])

    def test_multiple_changed_files_deduplicate_affected_paths(self):
        files = {
            "app.py": "import helpers\n",
            "helpers.py": "value = 1\n",
        }
        result = analyze_change_impact(files, ["helpers.py", "app.py"])
        self.assertEqual(result["affected_files"], ["app.py"])
        self.assertEqual(result["affected_file_count"], 1)

    def test_unknown_changed_paths_are_reported(self):
        result = analyze_change_impact({"main.py": "value = 1\n"}, ["missing.py"])
        self.assertEqual(result["unknown_changed_files"], ["missing.py"])
        self.assertEqual(result["changed_files"], [])
        self.assertEqual(result["affected_files"], [])

    def test_cycle_does_not_loop_forever(self):
        files = {
            "alpha.py": "import beta\n",
            "beta.py": "import alpha\n",
        }
        result = analyze_change_impact(files, ["alpha.py"])
        self.assertEqual(result["affected_files"], ["beta.py"])

    def test_rejects_invalid_changed_paths(self):
        with self.assertRaises(TypeError):
            analyze_change_impact({}, "main.py")
        with self.assertRaises(ValueError):
            analyze_change_impact({}, [""])


if __name__ == "__main__":
    unittest.main()
