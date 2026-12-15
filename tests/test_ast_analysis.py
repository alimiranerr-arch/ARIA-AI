import unittest

from aria.ast_analysis import analyze_python_ast


class PythonAstAnalysisTests(unittest.TestCase):
    def test_extracts_nested_structure_and_calls(self):
        source = (
            "import os\\n"
            "class Greeter:\\n"
            "    async def greet(self, name):\\n"
            "        print(name)\\n"
            "def main():\\n"
            "    os.getcwd()\\n"
        )
        result = analyze_python_ast(source)
        self.assertTrue(result["valid_syntax"])
        self.assertEqual(result["classes"][0]["name"], "Greeter")
        self.assertEqual([item["name"] for item in result["functions"]], ["greet", "main"])
        self.assertIn("os.getcwd", [item["name"] for item in result["calls"]])
        self.assertEqual(result["imports"], ["os"])

    def test_reports_syntax_error_without_execution(self):
        result = analyze_python_ast("def broken(:\\n    pass")
        self.assertFalse(result["valid_syntax"])
        self.assertIsNotNone(result["syntax_error"])
        self.assertEqual(result["functions"], [])

    def test_rejects_non_string_input(self):
        with self.assertRaises(TypeError):
            analyze_python_ast(None)


if __name__ == "__main__":
    unittest.main()
