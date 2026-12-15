import ast
import unittest

from aria.pytest_generator import generate_pytest_scaffold


class PytestGeneratorTests(unittest.TestCase):
    def test_generates_valid_reviewable_scaffold(self):
        source = (
            "def total(value, limit=5):\\n"
            "    if value > limit:\\n"
            "        raise ValueError('large')\\n"
            "    return value\\n"
        )
        result = generate_pytest_scaffold(source)
        self.assertTrue(result["valid_syntax"])
        self.assertGreater(result["test_count"], 0)
        ast.parse(result["generated_code"])
        self.assertIn("TODO", result["generated_code"])
        self.assertIn("test_total_normal_input", result["generated_code"])
        self.assertFalse(result["execution_performed"])

    def test_invalid_source_returns_no_code(self):
        result = generate_pytest_scaffold("def broken(:")
        self.assertFalse(result["valid_syntax"])
        self.assertEqual(result["generated_code"], "")
        self.assertEqual(result["test_count"], 0)

    def test_duplicate_function_names_get_unique_tests(self):
        source = "def same(a):\\n    return a\\n\\ndef same(b):\\n    return b"
        result = generate_pytest_scaffold(source)
        names = [line for line in result["generated_code"].splitlines() if line.startswith("def test_")]
        self.assertEqual(len(names), len(set(names)))

    def test_non_string_input_is_rejected(self):
        with self.assertRaises(TypeError):
            generate_pytest_scaffold(None)


if __name__ == "__main__":
    unittest.main()
