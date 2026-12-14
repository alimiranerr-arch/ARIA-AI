import unittest

from aria.learning_engine import LearningEngine, LessonError


LESSON = {
    "lesson_id": "python.variables.001",
    "language": "Python",
    "title": "Variables and basic types",
    "concept": "variables",
    "explanation": "A variable binds a name to a value.",
    "examples": ['name = "ARIA"', "count = 3", "ready = True"],
    "questions": [
        {"question_id": "q1", "prompt": "Which keyword is used to define a function in Python?",
         "accepted_answers": ["def"], "explanation": "def starts a function definition."},
        {"question_id": "q2", "prompt": "What type is True?",
         "accepted_answers": ["bool", "boolean"], "explanation": "True is a boolean value."},
    ],
}


class LearningEngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = LearningEngine()
        self.engine.add_lesson(LESSON)

    def test_teach_returns_content_and_questions_without_answers(self):
        taught = self.engine.teach("python.variables.001")
        self.assertEqual(taught["language"], "Python")
        self.assertEqual(len(taught["questions"]), 2)
        self.assertNotIn("accepted_answers", taught["questions"][0])

    def test_assessment_records_mastery(self):
        result = self.engine.assess("python.variables.001", {"q1": "def", "q2": "bool"})
        self.assertTrue(result.passed)
        self.assertEqual(result.score_percent, 100)
        self.assertEqual(self.engine.report()["mastered_lessons"], 1)

    def test_failed_assessment_does_not_mark_mastery(self):
        result = self.engine.assess("python.variables.001", {"q1": "function", "q2": "string"})
        self.assertFalse(result.passed)

    def test_requires_every_answer(self):
        with self.assertRaises(LessonError):
            self.engine.assess("python.variables.001", {"q1": "def"})

    def test_duplicate_lesson_is_rejected(self):
        with self.assertRaises(LessonError):
            self.engine.add_lesson(LESSON)


if __name__ == "__main__":
    unittest.main()
