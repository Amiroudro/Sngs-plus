"""Keep yesterday's exact source repeats behind fresh study candidates."""

import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from step7_page import build_page


class PreviousEditionSelectionTests(unittest.TestCase):
    def test_fresh_item_leads_and_repeat_is_flagged(self):
        def item(story_id, source, score):
            return {
                "id": story_id, "headline": story_id, "score": score,
                "topic_primary": "BD-ECO",
                "sources": [{"name": "Fixture", "url": source}],
            }

        old_url = "https://example.org/old"
        page = build_page(
            "2026-12-02",
            [item("repeat", old_url + "?utm_source=feed", 3),
             item("fresh", "https://example.org/fresh", 2)],
            previously_published_urls={old_url},
        )
        self.assertEqual(
            [(row["id"], row["repeated_source"]) for row in page["selection_order"]],
            [("fresh", False), ("repeat", True)],
        )
        self.assertEqual(page["balance"]["previous_edition_url_matches"], ["repeat"])


if __name__ == "__main__":
    unittest.main()
