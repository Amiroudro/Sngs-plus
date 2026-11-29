"""Replay treats incomplete selection as a review result, not a published edition."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from convert_to_app import reviewed_news_order
from replay_study_edition import main
from prepare_study_review import prepare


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
            (root / "index.json").write_text('{"editions": []}')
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
                                   str(assessment), "--published-editions", str(root),
                                   "--output", str(output)]), 1)
            report = json.loads((output / "study-selection.json").read_text())
            self.assertEqual(report["story_shortfall"], 11)
            self.assertEqual(report["vocabulary_shortfall"], 20)
            self.assertFalse((output / "app-format").exists())

    def test_review_binds_to_artifacts_and_preserves_selected_word_provenance(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            day = "2026-11-29"
            (root / "index.json").write_text('{"editions": []}')
            url = "https://example.org/story"
            editorial = "https://example.org/editorial"
            words = [{
                "Headword / phrase": f"term{index}", "Direct source URL": url,
                "Original example": f"Example for term{index}.", "Bangla meaning": "অর্থ",
            } for index in range(20)]
            files = {
                "page": {"editorial": {"item": {"url": editorial}},
                         "sections": {"news": [{"id": str(i), "headline": f"Story {i}"}
                                               for i in range(11)]}},
                "articles": {"articles": [{"id": "0", "url": url}]},
                "questions": {},
                "vocab": {"words": words[:1], "word_candidates": words},
            }
            for name, content in files.items():
                (root / f"{name}-{day}.json").write_text(json.dumps(content))
            worksheet = prepare(root, day, [])
            self.assertEqual(len(worksheet["vocabulary"]), 20)
            self.assertFalse(worksheet["stories"][0]["central_claims_reviewed"])
            worksheet["editorial"].update(
                central_claims_reviewed=True, bangla_reviewed=True, prose={"bn": "fixture"})
            for entry in worksheet["stories"]:
                entry.update(
                    syllabus={"fit": 4, "topic_id": "banking", "track_id": "bank"},
                    significance=2, learning_value=2, central_claims_reviewed=True,
                    bangla_reviewed=True, prose={"bn": "fixture"},
                )
            for entry in worksheet["vocabulary"]:
                entry.update(base_form_verified=True, reusable=True,
                             exam_uses=[{"verified": True, "skill": "cloze", "reason": "fixture"}])
            assessments = root / "review.json"
            assessments.write_text(json.dumps(worksheet))
            command = ["--date", day, "--run-dir", str(root), "--assessments", str(assessments),
                       "--published-editions", str(root)]
            with patch("replay_study_edition.convert", return_value=(
                {"self_checks": [{"ok": True}]}, None, None, None
            )) as convert:
                self.assertEqual(main([*command, "--output", str(root / "staged")]), 0)
                self.assertEqual(convert.call_args.kwargs["reviewed_words"], words)
                prior = "2026-11-28"
                history = {"editions": [{"edition_date": prior, "status": "published"}]}
                (root / "index.json").write_text(json.dumps(history))
                (root / f"data-{prior}.json").write_text(json.dumps({
                    "edition_date": prior, "status": "published", "words": [words[0]],
                }))
                repeated = root / "repeated"
                self.assertEqual(main([*command, "--output", str(repeated)]), 1)
                rejected = json.loads((repeated / "study-selection.json").read_text())
                self.assertEqual(rejected["vocabulary_shortfall"], 1)
                (root / "index.json").write_text('{"editions": []}')
                (root / f"questions-{day}.json").write_text('{"changed": true}')
                self.assertEqual(main([*command, "--output", str(root / "changed")]), 1)
                self.assertEqual(convert.call_count, 1)


if __name__ == "__main__":
    unittest.main()
