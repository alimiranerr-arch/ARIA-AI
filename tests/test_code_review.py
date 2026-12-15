import unittest

from aria.code_review import review_code


class CodeReviewTests(unittest.TestCase):
    def test_python_eval_warning(self):
        result = review_code("value = eval(user_input)", "app.py")
        self.assertEqual(result["language"], "Python")
        self.assertEqual(result["findings"][0]["rule_id"], "PY002")
        self.assertIn("not executed", result["review_scope"])

    def test_javascript_debugger(self):
        result = review_code("debugger;", "app.js")
        self.assertEqual(result["findings"][0]["rule_id"], "JS003")

    def test_unknown_language_is_safe(self):
        result = review_code("some unknown syntax", "file.unknown")
        self.assertIsNone(result["language"])
        self.assertEqual(result["findings"], [])

    def test_comments_are_ignored(self):
        result = review_code("# eval(user_input)", "app.py")
        self.assertEqual(result["findings"], [])


if __name__ == "__main__":
    unittest.main()
