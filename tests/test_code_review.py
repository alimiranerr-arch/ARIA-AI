import unittest

from aria.code_review import review_code


class CodeReviewTests(unittest.TestCase):
    def test_python_eval_warning(self):
        result = review_code("value = eval(user_input)", "app.py")
        self.assertEqual(result["language"], "Python")
        self.assertEqual(result["findings"][0]["rule_id"], "PY002")
        self.assertIn("not executed", result["review_scope"])

    def test_python_ignores_comments_and_string_literals(self):
        source = (
            "# eval(user_input)\\n"
            "message = 'eval(user_input) and value == None'\\n"
            "value = None\\n"
            "if value == None:\\n"
            "    pass\\n"
        )
        result = review_code(source, "app.py")
        self.assertEqual([item["rule_id"] for item in result["findings"]], ["PY001"])

    def test_python_wildcard_import(self):
        result = review_code("from module import *", "app.py")
        self.assertEqual(result["findings"][0]["rule_id"], "PY003")

    def test_javascript_debugger(self):
        result = review_code("debugger;", "app.js")
        self.assertEqual(result["findings"][0]["rule_id"], "JS003")

    def test_javascript_strict_equality_is_not_flagged(self):
        result = review_code("if (a === b) {}", "app.js")
        self.assertEqual(result["findings"], [])

    def test_unknown_language_is_safe(self):
        result = review_code("some unknown syntax", "file.unknown")
        self.assertIsNone(result["language"])
        self.assertEqual(result["findings"], [])

    def test_non_string_input_is_rejected(self):
        with self.assertRaises(TypeError):
            review_code(None, "app.py")


if __name__ == "__main__":
    unittest.main()
