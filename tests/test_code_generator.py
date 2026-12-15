import unittest

from aria.code_generator import generate_function


class CodeGeneratorTests(unittest.TestCase):
    def test_generates_all_supported_languages(self):
        expected = {
            "Python": "def greet(name):",
            "JavaScript": "function greet(name)",
            "TypeScript": "function greet(name: unknown): unknown",
            "Java": "void greet(Object name)",
            "Swift": "func greet(name: Any)",
        }
        for language, signature in expected.items():
            with self.subTest(language=language):
                self.assertIn(signature, generate_function(language, "greet", ["name"]))

    def test_alias_is_supported(self):
        self.assertIn("def add(a, b):", generate_function("py", "add", ["a", "b"]))

    def test_rejects_invalid_identifiers(self):
        with self.assertRaises(ValueError):
            generate_function("Python", "bad-name")
        with self.assertRaises(ValueError):
            generate_function("Python", "greet", ["x); import os"])

    def test_rejects_duplicate_or_reserved_parameters(self):
        with self.assertRaises(ValueError):
            generate_function("JavaScript", "run", ["value", "value"])
        with self.assertRaises(ValueError):
            generate_function("Java", "run", ["class"])

    def test_does_not_accept_arbitrary_body(self):
        with self.assertRaises(TypeError):
            generate_function("Python", "run", [], body="dangerous()")


if __name__ == "__main__":
    unittest.main()
