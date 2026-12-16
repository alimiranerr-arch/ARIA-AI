import unittest

from aria.language_structure import analyze_language_structure


class LanguageStructureTests(unittest.TestCase):
    def test_javascript_declarations(self):
        result = analyze_language_structure(
            "import thing from 'pkg';\nconst answer = (x) => x + 1;\nclass Box {}\n",
            "app.js",
        )
        self.assertEqual(result["functions"], ["answer"])
        self.assertEqual(result["types"], ["Box"])
        self.assertEqual(result["variables"], ["answer"])
        self.assertEqual(result["imports"], ["pkg"])

    def test_typescript_types_and_functions(self):
        result = analyze_language_structure(
            "interface User {}\ntype Id = string;\nfunction loadUser() {}\n",
            "app.ts",
        )
        self.assertEqual(result["types"], ["User", "Id"])
        self.assertEqual(result["functions"], ["loadUser"])

    def test_java_method_and_type(self):
        result = analyze_language_structure(
            "import java.util.List;\npublic class Store {\n"
            " public static int count() { return 1; }\n}\n",
            "Store.java",
        )
        self.assertEqual(result["types"], ["Store"])
        self.assertEqual(result["functions"], ["count"])
        self.assertEqual(result["imports"], ["java.util.List"])

    def test_swift_declarations(self):
        result = analyze_language_structure(
            "import Foundation\nstruct User {}\nfunc greet(name: String) {}\n"
            "let title = \"Hello\"\n",
            "Main.swift",
        )
        self.assertEqual(result["types"], ["User"])
        self.assertEqual(result["functions"], ["greet"])
        self.assertIn("title", result["variables"])

    def test_python_not_misrepresented_as_heuristic_parser(self):
        result = analyze_language_structure("def f(): pass", "main.py")
        self.assertFalse(result["supported"])
        self.assertEqual(result["analysis_kind"], "unsupported")

    def test_does_not_execute_source(self):
        result = analyze_language_structure("const x = 1;", "app.js")
        self.assertFalse(result["execution_performed"])

    def test_non_string_source_rejected(self):
        with self.assertRaises(TypeError):
            analyze_language_structure(None)


if __name__ == "__main__":
    unittest.main()
