import ast
import unittest

from aria.development_assistant import analyze_development_task


class DevelopmentAssistantTests(unittest.TestCase):
    def test_python_pipeline_combines_static_tools(self):
        source = (
            "def total(value, limit=5):\n"
            "    if value > limit:\n"
            "        raise ValueError('large')\n"
            "    return value\n"
        )
        result = analyze_development_task(source, filename="sample.py")
        self.assertEqual(result["language"], "Python")
        self.assertTrue(result["supported"])
        self.assertTrue(result["python_ast"]["valid_syntax"])
        self.assertGreater(result["pytest_scaffold"]["test_count"], 0)
        ast.parse(result["pytest_scaffold"]["generated_code"])
        self.assertFalse(result["execution_performed"])
        self.assertFalse(result["overview"]["execution_performed"])

    def test_non_python_language_skips_python_specific_tools(self):
        source = "const greet = (name) => console.log(name);"
        result = analyze_development_task(source, filename="greet.js")
        self.assertEqual(result["language"], "JavaScript")
        self.assertIsNone(result["python_ast"])
        self.assertIsNone(result["test_suggestions"])
        self.assertIsNone(result["pytest_scaffold"])
        self.assertEqual(result["language_structure"]["functions"], ["greet"])
        self.assertEqual(result["language_structure"]["language"], "JavaScript")
        self.assertFalse(result["execution_performed"])


    def test_typescript_java_and_swift_reach_integrated_structure_reader(self):
        cases = [
            ("interface User {}\\nfunction loadUser() {}\\n", "User.ts", "TypeScript", "loadUser"),
            ("public class Store { public static int count() { return 1; } }", "Store.java", "Java", "count"),
            ("struct User {}\\nfunc greet(name: String) {}", "Main.swift", "Swift", "greet"),
        ]
        for source, filename, language, function_name in cases:
            with self.subTest(language=language):
                result = analyze_development_task(source, filename=filename)
                self.assertEqual(result["language"], language)
                self.assertTrue(result["language_structure"]["supported"])
                self.assertIn(function_name, result["language_structure"]["functions"])
                self.assertFalse(result["language_structure"]["execution_performed"])
                self.assertIsNone(result["python_ast"])

    def test_unknown_language_is_reported_without_python_fallback(self):
        result = analyze_development_task("plain text without code markers")
        self.assertIsNone(result["language"])
        self.assertFalse(result["supported"])
        self.assertIsNone(result["python_ast"])

    def test_non_string_input_is_rejected(self):
        with self.assertRaises(TypeError):
            analyze_development_task(None)


if __name__ == "__main__":
    unittest.main()
