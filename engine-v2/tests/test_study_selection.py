import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from syllabus_suggestions import suggest_topics
from study_selection import assess_story, build_selection_review


class StudySelectionTests(unittest.TestCase):
    def test_syndication_does_not_raise_study_value(self):
        story = assess_story({
            "story_id": "routine", "significance": 0, "learning_value": 0,
            "publisher_count": 8,
        })
        self.assertEqual(story["treatment"], "archive_only")

    def test_reference_requires_a_verified_exam_question(self):
        candidate = {
            "story_id": "law", "syllabus": {"fit": 4, "topic_id": "law", "track_id": "bcs"},
            "significance": 2, "learning_value": 2,
            "past_papers": [{"verified": True, "exam": "fixture", "year": 2020,
                             "question_ref": "", "connection": "same concept"}],
        }
        self.assertEqual(assess_story(candidate)["exam_relevance_score_0_10"], 8)
        candidate["past_papers"][0]["question_ref"] = "fixture-question"
        self.assertEqual(assess_story(candidate)["exam_relevance_score_0_10"], 10)

    def test_review_holds_story_and_words_remain_selective(self):
        story = {
            "story_id": "bank", "syllabus": {"fit": 4, "topic_id": "bank", "track_id": "bank"},
            "significance": 2, "learning_value": 2, "bangla_reviewed": True,
            "central_claims_reviewed": True,
        }
        word = {
            "headword": "curb", "base_form_verified": True, "story_id": "bank",
            "source_ref": "fixture", "example": "The measure could curb inflation.",
            "bangla_meaning": "নিয়ন্ত্রণ করা", "reusable": True,
            "exam_uses": [{"verified": True, "skill": "cloze", "reason": "common context"}],
        }
        payload = {
            "stories": [story, {**story, "story_id": "held", "bangla_reviewed": False}],
            "published_headwords": [" CURB "],
            "vocabulary": [word, {**word, "headword": "curbing", "base_form_verified": False},
                           {**word, "headword": "esoteric", "exam_uses": []}],
        }
        report = build_selection_review(payload)
        self.assertEqual(report["briefing_story_ids"], ["bank"])
        self.assertEqual(report["vocabulary_shortfall"], 20)
        self.assertEqual(
            [entry["reason"] for entry in report["rejected_vocabulary"]],
            ["already_used", "base_form_unverified", "insufficient_exam_value"],
        )
        payload["published_headwords"] = []
        self.assertEqual(build_selection_review(payload)["vocabulary"], [word])

    def test_syllabus_suggestions_link_supported_topics_to_official_sections(self):
        self.assertEqual(suggest_topics({"headline": "Police investigate a local theft"}), [])
        suggestions = suggest_topics({
            "headline": "High Court reviews changes to school admission",
            "facts_en": [{"quote": "The Ministry published the revised education policy."}],
        })
        self.assertEqual({row["topic_id"] for row in suggestions},
                         {"BD-LAW-JUSTICE", "BD-EDUCATION"})
        self.assertTrue(all(row["syllabus_url"].startswith("https://bpsc.gov.bd/")
                            and row["matched_terms"] for row in suggestions))


if __name__ == "__main__":
    unittest.main()
