import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import step1_collect as collector


def link(url):
    return f'<a href="/news.html?{urlencode({"url": url})}">Aggregator headline</a>'


class BangladeshNewsTests(unittest.TestCase):
    def test_only_original_publisher_pages_are_used(self):
        known = "https://publisher.example/story/known"
        eligible = "https://publisher.example/story/new"
        undated = "https://publisher.example/story/undated"
        denied = "https://denied.example/article"
        index = "".join(map(link, [known, eligible, eligible, denied, undated,
                                   "https://someone@publisher.example/article"]))
        page = '<meta property="og:title" content="Publisher headline">'
        dated = page + '<meta content="2026-12-02T03:00:00Z" property="article:published_time">'
        with (patch.object(collector, "_fetch_route", return_value=index),
              patch.object(collector.rights_registry, "page_metadata_decision",
                           side_effect=lambda url: (url.startswith("https://publisher.example/"), "")),
              patch.object(collector.rights_registry, "publisher_name", return_value="Publisher"),
              patch.object(collector.common, "robots_allowed", return_value=True),
              patch.object(collector.common, "fetch_text", side_effect=[dated, page]) as fetch):
            report = {}
            items = collector.collect_bangladesh_news(report, {}, [{"url": known}])
        self.assertEqual([call.args[0] for call in fetch.call_args_list], [eligible, undated])
        self.assertEqual([(row["url"], row["title"], row["source"]) for row in items],
                         [(eligible, "Publisher headline", "Publisher")])
        self.assertEqual(report["Bangladesh News discovery"]["items"], 1)


if __name__ == "__main__":
    unittest.main()
