import unittest

from aria.project_analyzer import analyze_project_files


class ProjectAnalyzerTests(unittest.TestCase):
    def test_maps_local_python_imports(self):
        files = {
            "app.py": "from helpers import format_name\n\ndef run(name):\n    return format_name(name)\n",
            "helpers.py": "def format_name(value):\n    return value.strip()\n",
        }
        result = analyze_project_files(files)
        self.assertEqual(result["file_count"], 2)
        self.assertEqual(
            result["local_dependencies"],
            [{"source": "app.py", "target": "helpers.py", "import": "helpers.format_name"}],
        )
        self.assertFalse(result["execution_performed"])

    def test_package_module_import_is_resolved(self):
        files = {
            "main.py": "import services.mailer\n",
            "services/__init__.py": "",
            "services/mailer.py": "def send():\n    pass\n",
        }
        result = analyze_project_files(files)
        self.assertEqual(result["local_dependencies"][0]["target"], "services/mailer.py")

    def test_non_python_files_are_still_analyzed(self):
        result = analyze_project_files({"index.js": "const value = 1;"})
        self.assertEqual(result["file_count"], 1)
        self.assertEqual(result["files"]["index.js"]["language"], "JavaScript")
        self.assertEqual(result["local_dependencies"], [])

    def test_invalid_python_syntax_does_not_crash_dependency_scan(self):
        result = analyze_project_files({"app.py": "from helpers import x\ndef broken(:"})
        self.assertEqual(result["local_dependencies"], [])

    def test_rejects_invalid_inputs(self):
        with self.assertRaises(TypeError):
            analyze_project_files([])
        with self.assertRaises(TypeError):
            analyze_project_files({"app.py": None})


if __name__ == "__main__":
    unittest.main()
