"""Regression tests for fail-closed source rights and robots enforcement."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))

import common
import rights_registry
import step1_collect


def approved_record():
    return {
        "publisher": "Test Publisher",
        "source_enabled": True,
        "metadata_status": "approved",
        "metadata_scope": "headline and publication date only",
        "metadata_evidence": "written permission reference TEST-001",
        "metadata_fields": ["title", "published_at"],
        "page_metadata_status": "approved",
        "page_metadata_scope": "headline metadata only",
        "page_metadata_evidence": "written permission reference TEST-001",
        "page_metadata_fields": ["title"],
        "image_metadata_status": "approved",
        "image_metadata_scope": "og:image URL metadata only",
        "image_metadata_evidence": "written permission reference TEST-004",
        "image_metadata_fields": ["og:image"],
        "body_status": "licensed",
        "body_scope": "full-text processing",
        "body_evidence": "written licence reference TEST-002",
        "automated_processing_status": "approved",
        "automated_processing_scope": "automated indexing and summarisation",
        "automated_processing_evidence": "written permission reference TEST-003",
        "automated_processing_uses": [
            "metadata_collection", "page_metadata_extraction",
            "body_extraction", "image_metadata_extraction"
        ],
        "reviewed_at": "2026-01-01",
        "review_due_at": "2099-01-01",
        "expires_at": "2099-01-01",
    }


class RightsRegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = {"version": 1, "policy": {"discovery_hosts": ["search.example"]},
                         "publishers": {"publisher.example": approved_record()}}

    def test_unknown_domain_denied(self):
        self.assertFalse(rights_registry.metadata_decision(
            "https://unknown.example/story", self.registry)[0])

    def test_disabled_publisher_denied(self):
        self.registry["publishers"]["publisher.example"]["source_enabled"] = False
        self.assertFalse(rights_registry.metadata_decision(
            "https://publisher.example/story", self.registry)[0])

    def test_pending_metadata_permission_is_denied(self):
        self.registry["publishers"]["publisher.example"]["metadata_status"] = "pending"
        self.assertFalse(rights_registry.metadata_decision(
            "https://publisher.example/story", self.registry)[0])

    def test_pending_page_metadata_permission_is_denied(self):
        self.registry["publishers"]["publisher.example"]["page_metadata_status"] = "pending"
        self.registry["publishers"]["publisher.example"]["body_status"] = "not_permitted"
        self.assertFalse(rights_registry.page_metadata_decision(
            "https://publisher.example/story", self.registry)[0])

    def test_malformed_publisher_record_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(
                '{"version": 1, "publishers": {"publisher.example": []}}',
                encoding="utf-8")
            with self.assertRaises(ValueError):
                rights_registry.load_registry(path)

    def test_missing_automated_processing_scope_denied(self):
        self.registry["publishers"]["publisher.example"]["automated_processing_scope"] = ""
        self.assertFalse(rights_registry.metadata_decision(
            "https://publisher.example/story", self.registry)[0])

    def test_expired_review_denied(self):
        self.registry["publishers"]["publisher.example"]["review_due_at"] = "2000-01-01"
        self.assertFalse(rights_registry.metadata_decision(
            "https://publisher.example/story", self.registry)[0])

    def test_metadata_scope_must_explicitly_include_required_fields(self):
        self.registry["publishers"]["publisher.example"]["metadata_fields"] = ["title"]
        self.assertFalse(rights_registry.metadata_decision(
            "https://publisher.example/story", self.registry)[0])

    def test_page_metadata_scope_must_explicitly_include_title(self):
        self.registry["publishers"]["publisher.example"]["page_metadata_fields"] = ["og:image"]
        self.registry["publishers"]["publisher.example"]["body_status"] = "not_permitted"
        self.assertFalse(rights_registry.page_metadata_decision(
            "https://publisher.example/story", self.registry)[0])

    def test_image_metadata_requires_its_own_permission(self):
        self.registry["publishers"]["publisher.example"]["image_metadata_status"] = "pending"
        self.assertFalse(rights_registry.image_metadata_decision(
            "https://publisher.example/story", self.registry)[0])

    def test_image_metadata_requires_explicit_processing_use(self):
        self.registry["publishers"]["publisher.example"]["automated_processing_uses"].remove(
            "image_metadata_extraction")
        self.assertFalse(rights_registry.image_metadata_decision(
            "https://publisher.example/story", self.registry)[0])

    def test_body_extraction_requires_explicit_processing_use(self):
        self.registry["publishers"]["publisher.example"]["automated_processing_uses"].remove(
            "body_extraction")
        self.assertFalse(rights_registry.body_decision(
            "https://publisher.example/story", self.registry)[0])

    def test_body_requires_separate_licence(self):
        self.registry["publishers"]["publisher.example"]["body_status"] = "not_permitted"
        self.assertFalse(rights_registry.body_decision(
            "https://publisher.example/story", self.registry)[0])

    def test_discovery_host_is_not_publisher_permission(self):
        self.assertTrue(rights_registry.discovery_host_allowed(
            "https://search.example/rss", self.registry))
        self.assertFalse(rights_registry.metadata_decision(
            "https://publisher.example/story", {
                "version": 1, "policy": {"discovery_hosts": ["search.example"]},
                "publishers": {}
            })[0])

    def test_metadata_filter_strips_unlicensed_excerpt(self):
        allowed, blocked = rights_registry.filter_metadata_items([{
            "url": "https://publisher.example/story", "title": "Headline",
            "summary": "Potentially unlicensed excerpt"
        }], self.registry)
        self.assertEqual(len(allowed), 1)
        self.assertEqual(allowed[0]["summary"], "")
        self.assertEqual(blocked, {})

    def test_invalid_registry_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text('{"version": 2, "publishers": {}}', encoding="utf-8")
            with self.assertRaises(ValueError):
                rights_registry.load_registry(path)


class CollectorEnforcementTests(unittest.TestCase):
    def test_denied_route_is_not_fetched(self):
        report, state = {}, {}
        with patch.object(rights_registry, "discovery_host_allowed", return_value=False), \
             patch.object(rights_registry, "metadata_decision",
                          return_value=(False, "not approved")), \
             patch.object(common, "robots_allowed", return_value=True), \
             patch.object(common, "fetch_text") as fetch:
            result = step1_collect._fetch_route(
                "https://publisher.example/feed", "test", report, "rss", state)
        self.assertIsNone(result)
        fetch.assert_not_called()
        self.assertIn("rights registry", report["test"]["status"])

    def test_body_permission_denial_prevents_network_request(self):
        article = {"url": "https://publisher.example/story"}
        with patch.object(rights_registry, "body_decision",
                          return_value=(False, "no body licence")), \
             patch.object(common, "fetch_text") as fetch:
            ok, tried = step1_collect.fetch_bodies_for_kept([article])
        self.assertEqual((ok, tried), (0, 0))
        fetch.assert_not_called()
        self.assertIn("rights denied", article["body_error"])

    def test_page_permission_denial_prevents_network_request(self):
        with patch.object(rights_registry, "page_metadata_decision",
                          return_value=(False, "page metadata pending")), \
             patch.object(common, "fetch_text") as fetch:
            title, image = step1_collect._resolve_one_page({
                "url": "https://publisher.example/story"
            })
        self.assertEqual((title, image), ("", ""))
        fetch.assert_not_called()

    def test_image_metadata_is_not_extracted_without_its_own_permission(self):
        html = ('<meta property="og:title" content="Headline">'
                '<meta property="og:image" content="https://publisher.example/image.jpg">')
        with patch.object(rights_registry, "page_metadata_decision",
                          return_value=(True, "approved")), \
             patch.object(rights_registry, "image_metadata_decision",
                          return_value=(False, "image metadata pending")), \
             patch.object(common, "robots_allowed", return_value=True), \
             patch.object(common, "fetch_text", return_value=html):
            title, image = step1_collect._resolve_one_page({
                "url": "https://publisher.example/story"
            })
        self.assertEqual(title, "Headline")
        self.assertEqual(image, "")

    def test_discovery_route_still_requires_item_publisher_rights(self):
        registry = {"version": 1, "policy": {"discovery_hosts": ["search.example"]},
                    "publishers": {}}
        permitted, blocked = rights_registry.filter_metadata_items([{
            "url": "https://unmapped.example/story", "title": "Headline",
            "summary": ""
        }], registry)
        self.assertEqual(permitted, [])
        self.assertEqual(blocked.get("unmapped.example"), 1)

    def test_robots_failure_is_denied(self):
        with patch.object(common, "_robots_rules_for_host", return_value=None):
            self.assertFalse(common.robots_allowed("https://publisher.example/story"))

    def test_invalid_robots_url_is_denied(self):
        self.assertFalse(common.robots_allowed("file:///etc/passwd"))

    def test_robots_disallow_rule_is_enforced(self):
        with patch.object(common, "_robots_rules_for_host",
                          return_value=[(False, "/private")]):
            self.assertFalse(common.robots_allowed(
                "https://publisher.example/private/story"))

    def test_robots_timeout_or_fetch_failure_is_denied(self):
        with patch.object(common, "_robots_rules_for_host", return_value=None):
            self.assertFalse(common.robots_allowed(
                "https://publisher.example/story"))

    def test_robots_fetch_failure_is_reported_as_unknown(self):
        common.ROBOTS_FETCH_FAILURES["publisher.example"] = "timeout"
        try:
            status, reason = common.robots_block_status(
                "https://publisher.example/story")
            self.assertEqual(status, "robots_unknown")
            self.assertIn("timeout", reason)
        finally:
            common.ROBOTS_FETCH_FAILURES.pop("publisher.example", None)

    def test_robots_disallow_is_reported_separately(self):
        common.ROBOTS_FETCH_FAILURES.pop("publisher.example", None)
        status, reason = common.robots_block_status(
            "https://publisher.example/private/story")
        self.assertEqual(status, "robots_denied")
        self.assertIn("disallows", reason)

    def test_checked_in_rights_ledger_has_explicit_operation_fields(self):
        registry = rights_registry.load_registry()
        self.assertEqual(len(registry["publishers"]), 55)
        for record in registry["publishers"].values():
            self.assertIsInstance(record.get("metadata_fields"), list)
            self.assertIsInstance(record.get("page_metadata_fields"), list)
            self.assertIsInstance(record.get("image_metadata_fields"), list)
            self.assertIsInstance(record.get("automated_processing_uses"), list)


    def test_network_calls_are_centralised_in_shared_transport(self):
        import ast
        import os
        violations = []
        for root, _, files in os.walk(ENGINE):
            for filename in files:
                if not filename.endswith(".py") or filename == "common.py" \
                        or filename.startswith("test_"):
                    continue
                path = Path(root) / filename
                tree = ast.parse(path.read_text(encoding="utf-8"))
                for node in ast.walk(tree):
                    if not isinstance(node, ast.Call):
                        continue
                    func = node.func
                    if isinstance(func, ast.Attribute):
                        chain = []
                        current = func
                        while isinstance(current, ast.Attribute):
                            chain.append(current.attr)
                            current = current.value
                        if isinstance(current, ast.Name):
                            chain.append(current.id)
                        dotted = ".".join(reversed(chain))
                        if dotted in {
                            "urllib.request.urlopen", "requests.get",
                            "requests.post", "httpx.get", "httpx.post",
                            "socket.create_connection"
                        }:
                            violations.append(f"{path}:{node.lineno}:{dotted}")
        self.assertEqual(violations, [])

    def test_collector_network_entrypoints_have_policy_guards(self):
        import ast
        path = ENGINE / "step1_collect.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        expected = {
            "_fetch_route": ("metadata_decision", "discovery_host_allowed", "robots_allowed"),
            "fetch_bodies_for_kept": ("body_decision", "robots_allowed"),
            "_resolve_one_page": ("page_metadata_decision", "image_metadata_decision",
                                  "robots_allowed"),
        }
        found = {}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in expected:
                found[node.name] = ast.get_source_segment(
                    path.read_text(encoding="utf-8"), node) or ""
        self.assertEqual(set(found), set(expected))
        for function, guards in expected.items():
            for guard in guards:
                self.assertIn(guard, found[function],
                              f"{function} missing {guard} policy guard")



class SafeTransportTests(unittest.TestCase):
    @staticmethod
    def public_resolver(host, port, type=None):
        import socket
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    @staticmethod
    def private_resolver(host, port, type=None):
        import socket
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]

    def test_public_destination_passes_validation(self):
        value = common.validate_public_http_url(
            "https://publisher.example/news", resolver=self.public_resolver)
        self.assertEqual(value, "https://publisher.example/news")

    def test_private_ip_literal_is_rejected(self):
        with self.assertRaises(ValueError):
            common.validate_public_http_url("http://127.0.0.1/admin")

    def test_private_dns_answer_is_rejected(self):
        with self.assertRaises(ValueError):
            common.validate_public_http_url(
                "https://publisher.example/", resolver=self.private_resolver)

    def test_mixed_public_and_private_dns_answers_are_rejected(self):
        import socket
        def mixed(host, port, type=None):
            return [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port)),
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.8", port)),
            ]
        with self.assertRaises(ValueError):
            common.validate_public_http_url("https://publisher.example/", resolver=mixed)

    def test_credentials_in_url_are_rejected(self):
        with self.assertRaises(ValueError):
            common.validate_public_http_url("https://user:pass@publisher.example/")

    def test_non_http_scheme_is_rejected(self):
        with self.assertRaises(ValueError):
            common.validate_public_http_url("file:///etc/passwd")

    def test_non_standard_port_is_rejected(self):
        with self.assertRaises(ValueError):
            common.validate_public_http_url(
                "https://publisher.example:8443/", resolver=self.public_resolver)

    def test_cross_host_redirect_is_blocked(self):
        import urllib.error
        import urllib.request
        from unittest.mock import patch
        request = urllib.request.Request("https://publisher.example/story")
        with patch.object(common, "_pin_url"):
            with self.assertRaises(urllib.error.HTTPError):
                common._SafeRedirectHandler().redirect_request(
                    request, None, 302, "Found", {}, "https://attacker.example/")

    def test_paywall_redirect_is_blocked(self):
        import urllib.error
        import urllib.request
        from unittest.mock import patch
        request = urllib.request.Request("https://publisher.example/story")
        with patch.object(common, "validate_public_http_url"):
            with self.assertRaises(urllib.error.HTTPError):
                common._SafeRedirectHandler().redirect_request(
                    request, None, 302, "Found", {}, "https://publisher.example/subscribe")

    def test_challenge_redirect_is_blocked(self):
        import urllib.error
        import urllib.request
        from unittest.mock import patch
        request = urllib.request.Request("https://publisher.example/story")
        with patch.object(common, "validate_public_http_url"):
            with self.assertRaises(urllib.error.HTTPError):
                common._SafeRedirectHandler().redirect_request(
                    request, None, 302, "Found", {},
                    "https://publisher.example/cdn-cgi/challenge-platform/")


    def test_https_downgrade_redirect_is_blocked(self):
        import urllib.error
        import urllib.request
        from unittest.mock import patch
        request = urllib.request.Request("https://publisher.example/story")
        with patch.object(common, "validate_public_http_url"):
            with self.assertRaises(urllib.error.HTTPError):
                common._SafeRedirectHandler().redirect_request(
                    request, None, 302, "Found", {}, "http://publisher.example/story")

    def test_same_host_redirect_is_revalidated(self):
        import urllib.request
        from unittest.mock import patch
        request = urllib.request.Request("https://publisher.example/old")
        with patch.object(common, "_pin_url",
                          side_effect=lambda url: url) as validate:
            redirected = common._SafeRedirectHandler().redirect_request(
                request, None, 302, "Found", {}, "/new")
        self.assertEqual(redirected.full_url, "https://publisher.example/new")
        validate.assert_called_once_with("https://publisher.example/new")

    def test_fetch_rejects_private_target_before_open(self):
        from unittest.mock import patch
        with patch("urllib.request.build_opener") as build:
            with self.assertRaises(ValueError):
                common.fetch("http://127.0.0.1/secret")
            build.assert_not_called()

    def test_oversized_response_is_rejected(self):
        from unittest.mock import patch
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def geturl(self):
                return "https://publisher.example/"
            def read(self, size=-1):
                return b"12345"
        with patch.object(common, "MAX_RESPONSE_BYTES", 4), \
             patch.object(common, "_pin_url",
                          return_value="https://publisher.example/"), \
             patch("urllib.request.build_opener") as build:
            build.return_value.open.return_value = Response()
            with self.assertRaises(ValueError):
                common.fetch("https://publisher.example/")

    def test_socket_connects_to_the_validated_pinned_ip(self):
        from unittest.mock import patch
        common._PINNED_DNS.destinations = {
            ("publisher.example", 80): ["93.184.216.34"]
        }
        connection = common._PinnedHTTPConnection("publisher.example", timeout=3)
        with patch.object(common.socket, "create_connection", return_value="socket") as connect:
            self.assertEqual(connection._connect_to_pinned_ip(), "socket")
        self.assertEqual(connect.call_args.args[0], ("93.184.216.34", 80))
        common._PINNED_DNS.destinations = {}

    def test_environment_proxies_are_disabled(self):
        import urllib.request
        from unittest.mock import patch
        with patch.object(common, "_pin_url",
                          return_value="https://publisher.example/"):
            with patch("urllib.request.build_opener") as build:
                build.return_value.open.side_effect = OSError("test stop")
                with self.assertRaises(OSError):
                    common.fetch("https://publisher.example/")
                handlers = build.call_args.args
                proxy_handlers = [h for h in handlers
                                  if isinstance(h, urllib.request.ProxyHandler)]
                self.assertEqual(len(proxy_handlers), 1)
                self.assertEqual(proxy_handlers[0].proxies, {})


if __name__ == "__main__":
    unittest.main()
