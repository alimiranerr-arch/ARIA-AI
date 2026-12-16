import json
import unittest
from pathlib import Path

from training.programming_learning_ledger import (
    build_learning_stage, record_professional_assessment, record_video_review,
)


class ProgrammingLearningLedgerTests(unittest.TestCase):
    def setUp(self):
        self.catalog = {"sources": [
            {"language": "JavaScript", "url": "https://youtu.be/js-one"},
            {"language": "Python", "url": "https://youtu.be/py-one"}]}
        self.stage = build_learning_stage(self.catalog, ["JavaScript", "Python"])

    def test_stage_has_two_languages_and_four_slots_each(self):
        self.assertEqual(list(self.stage["languages"]), ["JavaScript", "Python"])
        for entry in self.stage["languages"].values():
            self.assertEqual(len(entry["videos"]), 4)
            self.assertEqual(entry["proficiency_status"], "not_started")
            self.assertIsNone(entry["videos"][0]["understanding_score"])

    def test_missing_sources_are_not_invented(self):
        videos = self.stage["languages"]["JavaScript"]["videos"]
        self.assertEqual(videos[0]["source_url"], "https://youtu.be/js-one")
        self.assertIsNone(videos[1]["source_url"])

    def test_requires_two_distinct_languages(self):
        with self.assertRaises(ValueError):
            build_learning_stage(self.catalog, ["Python"])
        with self.assertRaises(ValueError):
            build_learning_stage(self.catalog, ["Python", "python"])

    def test_cannot_mark_missing_video_reviewed(self):
        with self.assertRaises(ValueError):
            record_video_review(self.stage, "JavaScript", 2, viewing_status="reviewed")

    def test_analysis_requires_transcript(self):
        with self.assertRaises(ValueError):
            record_video_review(self.stage, "JavaScript", 1, analysis_status="completed")

    def test_reviewed_video_requires_transcript_analysis_and_evidence(self):
        with self.assertRaises(ValueError):
            record_video_review(
                self.stage, "JavaScript", 1,
                source_url="https://example.test/js/1",
                viewing_status="reviewed",
            )

    def test_understanding_score_requires_evidence_ids(self):
        with self.assertRaises(ValueError):
            record_video_review(
                self.stage, "JavaScript", 1,
                source_url="https://example.test/js/1",
                transcript_status="available",
                analysis_status="completed",
                understanding_score=80,
            )

    def test_professional_100_requires_all_four_video_records(self):
        record_professional_assessment(self.stage, "JavaScript", 100, ["exam:js-final"])
        self.assertEqual(self.stage["languages"]["JavaScript"]["proficiency_status"], "not_started")
        for number in range(1, 5):
            record_video_review(
                self.stage, "JavaScript", number,
                source_url=f"https://example.test/js/{number}",
                viewing_status="reviewed", transcript_status="available",
                analysis_status="completed", understanding_score=100,
                evidence_ids=[f"video:js:{number}", f"exercise:js:{number}"],
            )
        self.assertEqual(self.stage["languages"]["JavaScript"]["proficiency_status"], "professional_100")

    def test_assessment_below_100_does_not_mark_professional(self):
        record_professional_assessment(self.stage, "Python", 99, ["exam:py-final"])
        self.assertEqual(
            self.stage["languages"]["Python"]["professional_assessment"]["status"],
            "needs_improvement",
        )

    def test_score_bounds_and_evidence(self):
        with self.assertRaises(ValueError):
            record_professional_assessment(self.stage, "Python", 101, ["exam"])
        with self.assertRaises(ValueError):
            record_professional_assessment(self.stage, "Python", 100, [])

    def test_real_stage_one_has_four_references_per_language(self):
        root = Path(__file__).resolve().parents[1]
        with (root / "data" / "programming_video_sources.json").open(encoding="utf-8") as stream:
            catalog = json.load(stream)
        stage = build_learning_stage(catalog, ["JavaScript", "Python"])
        self.assertEqual(list(stage["languages"]), ["JavaScript", "Python"])
        for language in ("JavaScript", "Python"):
            videos = stage["languages"][language]["videos"]
            self.assertEqual(len(videos), 4)
            self.assertTrue(all(video["source_url"] for video in videos))
            self.assertTrue(all(video["viewing_status"] == "not_started" for video in videos))


if __name__ == "__main__":
    unittest.main()
