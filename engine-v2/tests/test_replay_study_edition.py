"""Replay treats incomplete selection as a review result, not a published edition."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from convert_to_app import reviewed_news_order
from replay_study_edition import main


class StudyReplayTests(unittest.TestCase):
    def test_selection_order_controls_news_output(self):
        items = [{"id": str(index)} for index in range(12)]
        ids = [str(index) for index in reversed(range(11))]
        self.assertEqual([item["id"] for item in reviewed_news_order(items, ids, {})], ids)
        with self.assertRaisesRegex(ValueError, "duplicate or unknown"):
            reviewed_news_order(items, [*ids[:-1], "other"], {})

    def test_shortfall_keeps_a_review_report_without_app_files(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            day = "2026-11-29"
            editorial_url = "https://example.org/editorial"
            (root / f"page-{day}.json").write_text(json.dumps({
                "editorial": {"item": {"url": editorial_url}},
            }))
            assessment = root / "assessment.json"
            assessment.write_text(json.dumps({
                "edition_date": day,
                "editorial": {"url": editorial_url, "central_claims_reviewed": True,
                              "bangla_reviewed": True},
                "stories": [], "published_headwords": [], "vocabulary": [],
            }))
            output = root / "replay"
            self.assertEqual(main(["--date", day, "--run-dir", str(root), "--assessments",
                                   str(assessment), "--output", str(output)]), 1)
            report = json.loads((output / "study-selection.json").read_text())
            self.assertEqual(report["story_shortfall"], 11)
            self.assertEqual(report["vocabulary_shortfall"], 20)
            self.assertFalse((output / "app-format").exists())


if __name__ == "__main__":
    unittest.main()
