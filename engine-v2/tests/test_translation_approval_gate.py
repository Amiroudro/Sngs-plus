import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from convert_to_app import build_editorial_story, build_story_fields


class TranslationApprovalGateTests(unittest.TestCase):
    def test_regular_story_overlay_starts_unreviewed(self):
        item = {
            "id": "CA01",
            "headline": "IMF board approves a $442 million tranche for Bangladesh",
            "topic_primary": "INT-ORG",
            "date": "2026-11-15",
            "facts_en": [{
                "what": "IMF board approves tranche",
                "value": "442",
                "unit": "million",
                "date": "2026-11-13",
                "quote": "The IMF board approved a $442 million tranche for Bangladesh."
            }],
            "fact_lines": ["আইএমএফ বোর্ড কিস্তি বাংলাদেশ: ৪৪২ মিলিয়ন"],
            "sources": [{"name": "Example Publisher", "url": "https://example.com/story"}],
        }
        _, bangla, _ = build_story_fields(item, {}, "2026-11-15", {})
        self.assertEqual(bangla["translation_status"], "needs_review")

    def test_english_only_editorial_cannot_pass_as_bangla(self):
        with self.assertRaisesRegex(ValueError, "BN one_liner"):
            build_editorial_story({
                "headline": "Editorial headline",
                "summary": "The writer argues for policy reform.",
                "source": "Example",
                "url": "https://example.com/editorial",
            }, "2026-11-15", "ED01")

    def test_reviewed_editorial_gist_uses_supplied_bangla(self):
        prose = {
            "en": {
                "headline": "Editorial on policy reform",
                "one_liner": "The writer argues for changes to public policy.",
                "summary": "The editorial calls for a review of the existing policy.",
                "why_it_matters": "Candidates can practice explaining the proposed change.",
            },
            "bn": {
                "headline": "নীতি সংস্কার নিয়ে সম্পাদকীয়",
                "one_liner": "লেখক সরকারি নীতি সংস্কারের পক্ষে যুক্তি দিয়েছেন।",
                "summary": "সম্পাদকীয়তে বর্তমান নীতি পর্যালোচনার আহ্বান জানানো হয়েছে।",
                "why_it_matters": "প্রস্তাবিত পরিবর্তন ব্যাখ্যা করার অনুশীলন করা যায়।",
            },
        }
        _, bangla, _ = build_editorial_story({
            "headline": "Editorial headline",
            "summary": "The writer argues for policy reform.",
            "source": "Example",
            "url": "https://example.com/editorial",
        }, "2026-11-15", "ED01", reviewed_prose=prose)
        self.assertEqual(bangla["one_liner"], prose["bn"]["one_liner"])
        self.assertEqual(bangla["translation_status"], "needs_review")
        prose["bn"]["one_liner"] = prose["en"]["one_liner"]
        with self.assertRaisesRegex(ValueError, "BN one_liner"):
            build_editorial_story({}, "2026-11-15", "ED01", reviewed_prose=prose)


if __name__ == "__main__":
    unittest.main()
