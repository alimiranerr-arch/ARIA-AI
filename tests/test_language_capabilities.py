import unittest

from aria.language_capabilities import (
    get_language_capabilities,
    language_learning_status,
)


class LanguageCapabilitiesTests(unittest.TestCase):
    def test_all_five_existing_languages_have_explicit_profiles(self):
        profiles = get_language_capabilities()
        self.assertEqual(
            list(profiles),
            ["Python", "JavaScript", "TypeScript", "Java", "Swift"],
        )
        self.assertEqual(len(profiles), 5)

    def test_python_only_ast_and_pytest_features_are_not_overstated(self):
        python = get_language_capabilities("py")["capabilities"]
        javascript = get_language_capabilities("js")["capabilities"]
        self.assertTrue(python["ast_analysis"])
        self.assertTrue(python["pytest_scaffold"])
        self.assertFalse(javascript["ast_analysis"])
        self.assertFalse(javascript["pytest_scaffold"])

    def test_no_language_is_claimed_video_trained(self):
        for profile in get_language_capabilities().values():
            self.assertFalse(profile["video_lessons_processed"])
            self.assertFalse(profile["model_trained_on_lessons"])
            self.assertFalse(profile["compile_or_execute"])

    def test_unknown_language_is_not_marked_supported(self):
        result = get_language_capabilities("Haskell")
        self.assertFalse(result["supported"])
        self.assertEqual(result["capabilities"], {})

    def test_results_are_defensive_copies(self):
        profile = get_language_capabilities("Python")
        profile["capabilities"]["ast_analysis"] = False
        self.assertTrue(get_language_capabilities("Python")["capabilities"]["ast_analysis"])

    def test_learning_status_separates_tools_from_training(self):
        status = language_learning_status()
        self.assertEqual(status["implemented_language_count"], 5)
        self.assertEqual(status["video_lessons_processed_language_count"], 0)
        self.assertFalse(status["model_trained_on_lessons"])


if __name__ == "__main__":
    unittest.main()
