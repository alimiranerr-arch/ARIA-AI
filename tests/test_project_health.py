import unittest

from aria.project_health import analyze_project_health


class ProjectHealthTests(unittest.TestCase):
    def test_aggregates_review_syntax_and_dependency_findings(self):
        files = {
            "main.py": "import pkg.missing\n",
            "evaluator.py": "value = eval('1 + 1')\n",
            "broken.py": "def broken(:\n",
            "pkg/__init__.py": "",
            "alpha.py": "import beta\n",
            "beta.py": "import alpha\n",
        }
        result = analyze_project_health(files)
        summary = result["summary"]
        kinds = {issue["kind"] for issue in result["issues"]}

        self.assertEqual(summary["file_count"], 6)
        self.assertGreaterEqual(summary["issue_count"], 4)
        self.assertIn("code_review", kinds)
        self.assertIn("syntax_error", kinds)
        self.assertIn("unresolved_local_import", kinds)
        self.assertIn("circular_dependency", kinds)
        self.assertFalse(result["execution_performed"])

    def test_clean_project_has_empty_issue_list(self):
        result = analyze_project_health({
            "main.py": "def add(left, right):\n    return left + right\n",
        })
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["summary"]["issue_count"], 0)
        self.assertEqual(result["summary"]["error_count"], 0)

    def test_reports_non_python_review_findings(self):
        result = analyze_project_health({
            "app.js": "if (value == 2) { console.log(value); }\n",
        })
        self.assertTrue(any(
            issue["kind"] == "code_review" and issue["rule_id"] == "JS001"
            for issue in result["issues"]
        ))

    def test_rejects_invalid_input(self):
        with self.assertRaises(TypeError):
            analyze_project_health([])


if __name__ == "__main__":
    unittest.main()
