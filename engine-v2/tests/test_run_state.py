"""Tests for crash-safe P1 run-state primitives."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))
import run_state


class RunStateTests(unittest.TestCase):
    def test_atomic_json_round_trip_and_unicode(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "state.json"
            run_state.atomic_write_json(path, {"headline": "বাংলাদেশ"})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")),
                             {"headline": "বাংলাদেশ"})
            self.assertFalse(list(path.parent.glob("*.tmp")))

    def test_fingerprint_is_key_order_independent(self):
        self.assertEqual(run_state.fingerprint({"a": 1, "b": 2}),
                         run_state.fingerprint({"b": 2, "a": 1}))

    def test_checkpoint_reusable_only_for_same_inputs_and_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "artifact.json"
            output.write_text('{"ok":true}', encoding="utf-8")
            state = run_state.RunState(root)
            state.record_stage("collect", "complete", inputs={"window": "x"},
                               outputs=[output], metrics={"items": 1})
            self.assertTrue(state.reusable("collect", {"window": "x"}))
            self.assertFalse(state.reusable("collect", {"window": "y"}))
            output.write_text('{"ok":false}', encoding="utf-8")
            self.assertFalse(state.reusable("collect", {"window": "x"}))

    def test_checkpoint_missing_output_not_reusable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "artifact"
            output.write_text("ok", encoding="utf-8")
            state = run_state.RunState(root)
            state.record_stage("stage", "complete", outputs=[output])
            output.unlink()
            self.assertFalse(state.reusable("stage"))

    def test_source_health_is_persisted_without_overwriting_other_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = run_state.RunState(tmp)
            state.update_source_health("source-a", status="healthy")
            state.update_source_health("source-b", status="stale")
            reopened = run_state.RunState(tmp)
            self.assertEqual(reopened.data["source_health"]["source-a"]["status"],
                             "healthy")
            self.assertEqual(reopened.data["source_health"]["source-b"]["status"],
                             "stale")

    def test_exclusive_lock_rejects_second_worker_and_releases(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "run.lock"
            with run_state.exclusive_run_lock(lock):
                with self.assertRaises(RuntimeError):
                    with run_state.exclusive_run_lock(lock):
                        pass
            self.assertFalse(lock.exists())

    def test_event_log_is_append_only_jsonl(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = run_state.RunState(tmp)
            state.event("first", count=1)
            state.event("second", count=2)
            rows = [json.loads(line) for line in state.events_path.read_text(
                encoding="utf-8").splitlines()]
            self.assertEqual([row["event"] for row in rows], ["first", "second"])

    def test_manifest_is_stable_and_detects_changed_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a, b = root / "a.json", root / "b.json"
            a.write_text("a", encoding="utf-8")
            b.write_text("b", encoding="utf-8")
            first = run_state.artifact_manifest([b, a], root)
            second = run_state.artifact_manifest([a, b], root)
            self.assertEqual(first, second)
            a.write_text("changed", encoding="utf-8")
            third = run_state.artifact_manifest([a, b], root)
            self.assertNotEqual(first["manifest_fingerprint"],
                                third["manifest_fingerprint"])

    def test_stage_timing_is_recorded_and_retry_resets_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = run_state.RunState(tmp)
            state.data["stages"]["collect"] = {
                "status": "failed", "started_at": "2000-01-01T00:00:00+00:00"
            }
            state.save()
            state.record_stage("collect", "running", inputs={"date": "2026-11-29"})
            started = state.data["stages"]["collect"]["started_at"]
            self.assertNotEqual(started, "2000-01-01T00:00:00+00:00")
            state.record_stage("collect", "complete", inputs={"date": "2026-11-29"})
            stage = state.data["stages"]["collect"]
            self.assertIsInstance(stage["duration_seconds"], (int, float))
            self.assertGreaterEqual(stage["duration_seconds"], 0)
            events = [json.loads(line) for line in state.events_path.read_text(
                encoding="utf-8").splitlines()]
            self.assertIn("duration_seconds", events[-1])

    def test_changed_rights_fingerprint_invalidates_collection_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "articles.json"
            output.write_text('{"articles":[]}', encoding="utf-8")
            state = run_state.RunState(root)
            approved = {"date": "2026-11-29", "rights_ledger_sha256": "approved-v1"}
            state.record_stage("collect", "complete", inputs=approved,
                               outputs=[output])
            self.assertTrue(state.reusable("collect", approved))
            changed = {"date": "2026-11-29", "rights_ledger_sha256": "approved-v2"}
            self.assertFalse(state.reusable("collect", changed))

    def test_daily_manifest_covers_nested_exports_and_excludes_runtime_state(self):
        sys.path.insert(0, str(ENGINE))
        import run_v2_daily
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            staged = root / "app-format"
            staged.mkdir()
            (staged / "data-2026-11-29.json").write_text('{"edition":1}', encoding="utf-8")
            (staged / "edition-2026-11-29.pdf").write_bytes(b"%PDF-test")
            (root / "run-state.json").write_text("{}", encoding="utf-8")
            (root / ".run.lock").write_text("{}", encoding="utf-8")
            path, manifest = run_v2_daily.write_edition_manifest(root, "2026-11-29")
            names = {entry["path"] for entry in manifest["artifacts"]}
            self.assertIn("app-format/data-2026-11-29.json", names)
            self.assertIn("app-format/edition-2026-11-29.pdf", names)
            self.assertNotIn("run-state.json", names)
            self.assertNotIn(".run.lock", names)
            self.assertTrue(path.is_file())

    def test_invalid_status_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = run_state.RunState(tmp)
            with self.assertRaises(ValueError):
                state.record_stage("bad", "done")


if __name__ == "__main__":
    unittest.main()
