import unittest

from aria.code_intelligence import analyze_code, detect_language, supported_languages


class CodeIntelligenceTests(unittest.TestCase):
    def test_supported_language_registry(self):
        self.assertEqual(
            supported_languages(),
            ["Python", "JavaScript", "TypeScript", "Java", "Swift"],
        )

    def test_detect_by_extension(self):
        self.assertEqual(detect_language("let x = 1", "app.ts"), "TypeScript")
        self.assertEqual(detect_language("print('hi')", "main.py"), "Python")

    def test_detect_by_hint(self):
        self.assertEqual(detect_language("anything", hint="js"), "JavaScript")

    def test_python_analysis_does_not_execute(self):
        result = analyze_code("import os\n\ndef greet():\n    return 'hi'\n", "main.py")
        self.assertEqual(result["language"], "Python")
        self.assertEqual(result["function_count"], 1)
        self.assertEqual(result["imports"], ["import os"])
        self.assertFalse(result["execution_performed"])

    def test_typescript_structure(self):
        result = analyze_code("import React from 'react';\ninterface User {}\n", "app.ts")
        self.assertEqual(result["language"], "TypeScript")
        self.assertEqual(result["class_count"], 1)


if __name__ == "__main__":
    unittest.main()
