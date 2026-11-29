import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
import json
from tempfile import TemporaryDirectory
from unittest.mock import patch

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))

from parallel_edition import main as run_parallel
from step1_collect import coverage_window, dedupe_by_url, parse_plain_sitemap, split_coverage  # noqa: E402


class CollectionPolicyTests(unittest.TestCase):
    def test_editorial_sections_are_not_silently_excluded(self):
        xml = """<urlset>
          <url><loc>https://example.com/sports/cricket-final-1</loc><lastmod>2026-11-14T10:00:00+06:00</lastmod></url>
          <url><loc>https://example.com/entertainment/film-awards-2</loc><lastmod>2026-11-14T10:00:00+06:00</lastmod></url>
          <url><loc>https://example.com/lifestyle/public-health-3</loc><lastmod>2026-11-14T10:00:00+06:00</lastmod></url>
          <url><loc>https://example.com/videos/interview-4</loc><lastmod>2026-11-14T10:00:00+06:00</lastmod></url>
          <url><loc>https://example.com/author/reporter-5</loc><lastmod>2026-11-14T10:00:00+06:00</lastmod></url>
        </urlset>"""
        cutoff = datetime(2026, 11, 12, tzinfo=timezone.utc)
        items = parse_plain_sitemap(
            xml, "Example Publisher", "test", cutoff=cutoff
        )
        urls = {item["url"] for item in items}
        self.assertEqual(len(urls), 3)
        self.assertTrue(any("/sports/" in url for url in urls))
        self.assertTrue(any("/entertainment/" in url for url in urls))
        self.assertTrue(any("/lifestyle/" in url for url in urls))
        self.assertFalse(any("/videos/" in url for url in urls))
        self.assertFalse(any("/author/" in url for url in urls))

    def test_coverage_uses_dhaka_boundaries_and_preserves_unknowns(self):
        start, end = coverage_window("2026-11-29")
        candidates = [
            {"url": "https://example.org/start", "published": "2026-11-28T01:47:00Z"},
            {"url": "https://example.org/end", "published": end.isoformat()},
            {"url": "https://example.org/old", "published": "2026-11-28T07:46:59+06:00"},
            {"url": "https://example.org/date-only", "published": "2026-11-29"},
            {"url": "https://example.org/modified", "last_modified": end.isoformat()},
        ]
        inside, unknown, before, after = split_coverage(candidates, start, end)
        self.assertEqual(inside, candidates[:1])
        self.assertEqual(unknown, candidates[-2:])
        self.assertEqual((before, after), (1, 1))
        self.assertEqual(dedupe_by_url([
            {"url": candidates[0]["url"], "published": ""}, candidates[0],
        ]), candidates[:1])

    def test_parallel_run_reports_blocked_registry_without_collecting(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root / "index.json").write_text('{"editions": []}')
            with patch("parallel_edition.subprocess.check_output", side_effect=["a" * 40, ""]), \
                    patch("parallel_edition.run") as run:
                code = run_parallel(["--date", "2026-11-29", "--published-editions",
                                     str(root), "--output", str(root / "trial")])
                run.assert_not_called()
            self.assertEqual(code, 1)
            result = json.loads((root / "trial" / "parallel-run.json").read_text())
            self.assertEqual(result["status"], "blocked_source_permissions")
            self.assertFalse(any(row["body_allowed"] for row in result["sources"]))


if __name__ == "__main__":
    unittest.main()
