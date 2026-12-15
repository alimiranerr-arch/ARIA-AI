import unittest

from aria.test_suggestions import suggest_python_tests


class TestSuggestionTests(unittest.TestCase):
    def test_suggests_cases_from_function_structure(self):
        source = (
            "def calculate(value, limit=10):\\n"
            "    if value > limit:\\n"
            "        raise ValueError('too large')\\n"
            "    return value\\n"
        )
        result = suggest_python_tests(source)
        self.assertTrue(result["valid_syntax"])
        item = result["suggestions"][0]
        self.assertEqual(item["function"], "calculate")
        self.assertEqual(item["required_arguments"], ["value"])
        self.assertEqual(item["optional_arguments"], ["limit"])
        names = [case["name"] for case in item["cases"]]
        self.assertIn("default_arguments", names)
        self.assertIn("boundary_inputs", names)
        self.assertIn("control_flow_paths", names)
        self.assertIn("error_behavior", names)

    def test_async_function_is_detected(self):
        result = suggest_python_tests("async def fetch(url):\\n    return url")
        self.assertTrue(result["suggestions"][0]["async"])

    def test_syntax_error_is_reported(self):
        result = suggest_python_tests("def broken(:")
        self.assertFalse(result["valid_syntax"])
        self.assertEqual(result["suggestions"], [])

    def test_non_string_input_is_rejected(self):
        with self.assertRaises(TypeError):
            suggest_python_tests(None)


if __name__ == "__main__":
    unittest.main()
