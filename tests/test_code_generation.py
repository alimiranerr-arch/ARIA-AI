import unittest

from aria.code_generation import CodeGenerationService, GenerationError


class FakeAdapter:
    def __init__(self, first, repaired=None):
        self.first = first
        self.repaired = repaired
        self.repair_calls = 0

    def generate(self, **kwargs):
        return self.first

    def repair(self, **kwargs):
        self.repair_calls += 1
        return self.repaired if self.repaired is not None else self.first


class CodeGenerationTests(unittest.TestCase):
    def test_generates_python_and_analyzes_it(self):
        service = CodeGenerationService(FakeAdapter("def add(a, b):\n    return a + b\n"))
        result = service.generate(language="Python", task="Create add", requirements=("Return sum",))
        self.assertTrue(result.ready_for_review)
        self.assertEqual(result.analysis.metrics["functions"], 1)

    def test_repairs_python_syntax_error(self):
        adapter = FakeAdapter("def add(:", "def add(a, b):\n    return a + b\n")
        result = CodeGenerationService(adapter).generate(
            language="Python", task="Create add", requirements=("Return sum",)
        )
        self.assertTrue(result.ready_for_review)
        self.assertEqual(result.repair_attempts, 1)

    def test_repair_limit_is_enforced(self):
        adapter = FakeAdapter("def broken(:")
        result = CodeGenerationService(adapter, max_repairs=1).generate(
            language="Python", task="Create function", requirements=("Valid syntax",)
        )
        self.assertFalse(result.ready_for_review)
        self.assertEqual(result.repair_attempts, 1)

    def test_javascript_never_claims_full_parser_validation(self):
        service = CodeGenerationService(FakeAdapter("function add(a,b) { return a+b; }"))
        result = service.generate(
            language="JavaScript", task="Create add", requirements=("Return sum",)
        )
        self.assertFalse(result.ready_for_review)
        self.assertIsNone(result.analysis.valid_syntax)


    def test_dynamic_python_code_blocks_review_readiness(self):
        service = CodeGenerationService(FakeAdapter("value = eval(user_input)"))
        result = service.generate(
            language="Python", task="Parse input", requirements=("Avoid unsafe dynamic execution",)
        )
        self.assertFalse(result.ready_for_review)
        self.assertTrue(any("Dynamic code" in item for item in result.blockers))

    def test_unsupported_language_is_rejected_before_adapter(self):
        with self.assertRaises(GenerationError):
            CodeGenerationService(FakeAdapter("x")).generate(
                language="Rust", task="Create", requirements=("Compile",)
            )

    def test_invalid_adapter_is_rejected(self):
        with self.assertRaises(GenerationError):
            CodeGenerationService(object())

    def test_empty_model_output_is_rejected(self):
        with self.assertRaises(GenerationError):
            CodeGenerationService(FakeAdapter(" ")).generate(
                language="Python", task="Create", requirements=("Return",)
            )

    def test_output_limit_is_enforced(self):
        with self.assertRaises(GenerationError):
            CodeGenerationService(FakeAdapter("x" * 101), max_output_chars=100).generate(
                language="Python", task="Create", requirements=("Return",)
            )


if __name__ == "__main__":
    unittest.main()
