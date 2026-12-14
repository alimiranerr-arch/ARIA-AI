import unittest

from aria.learning_stage import PROFESSIONAL_REVIEW_ITEMS, StageError, evaluate_stage


def gate(language, offset=0):
    return {
        "language": language,
        "verified_video_urls": [f"https://youtu.be/{language.lower()}{i + offset}" for i in range(4)],
        "media_ingested": True,
        "language_validation_passed": True,
        "assessment_percent": 90,
        "professional_review": {item: 100 for item in PROFESSIONAL_REVIEW_ITEMS},
        "automated_tests_passed": True,
    }


class LearningStageTests(unittest.TestCase):
    def test_stage_passes_only_when_both_languages_meet_every_gate(self):
        report = evaluate_stage("stage-001", [gate("Python"), gate("JavaScript", 10)])
        self.assertTrue(report.passed)
        self.assertEqual(len(report.languages_passed), 2)
        self.assertEqual(report.blockers, ())

    def test_professional_review_below_perfection_blocks_stage(self):
        python = gate("Python")
        python["professional_review"]["idiomatic_code_quality"] = 99
        report = evaluate_stage("stage-001", [python, gate("JavaScript", 10)])
        self.assertFalse(report.passed)
        self.assertTrue(any("idiomatic_code_quality" in item for item in report.blockers))


    def test_professional_review_requires_exactly_100_in_every_category(self):
        python = gate("Python")
        python["professional_review"]["testing_and_debugging"] = 99
        report = evaluate_stage("stage-001", [python, gate("JavaScript", 10)])
        self.assertFalse(report.passed)
        self.assertTrue(any("exactly 100%" in item for item in report.blockers))

    def test_each_language_requires_four_videos(self):
        python = gate("Python")
        python["verified_video_urls"] = python["verified_video_urls"][:3]
        report = evaluate_stage("stage-001", [python, gate("JavaScript", 10)])
        self.assertFalse(report.passed)

    def test_only_youtube_https_sources_are_accepted(self):
        python = gate("Python")
        python["verified_video_urls"][0] = "https://example.com/not-youtube"
        report = evaluate_stage("stage-001", [python, gate("JavaScript", 10)])
        self.assertFalse(report.passed)

    def test_media_and_tests_are_mandatory(self):
        python = gate("Python")
        python["media_ingested"] = False
        python["automated_tests_passed"] = False
        report = evaluate_stage("stage-001", [python, gate("JavaScript", 10)])
        self.assertFalse(report.passed)
        self.assertTrue(any("ingested" in item for item in report.blockers))
        self.assertTrue(any("automated tests" in item for item in report.blockers))

    def test_mastery_threshold_is_enforced(self):
        python = gate("Python")
        python["assessment_percent"] = 79
        report = evaluate_stage("stage-001", [python, gate("JavaScript", 10)])
        self.assertFalse(report.passed)

    def test_exactly_two_distinct_languages_required(self):
        with self.assertRaises(StageError):
            evaluate_stage("stage-001", [gate("Python"), gate("Python", 10)])

    def test_shared_video_urls_are_rejected(self):
        python = gate("Python")
        javascript = gate("JavaScript", 10)
        javascript["verified_video_urls"][0] = python["verified_video_urls"][0]
        report = evaluate_stage("stage-001", [python, javascript])
        self.assertFalse(report.passed)


if __name__ == "__main__":
    unittest.main()
