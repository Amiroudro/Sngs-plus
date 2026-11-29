"""Crash-safe run state, checkpoints and deterministic artifact manifests.

Stdlib-only primitives for engine-v2. A checkpoint is reusable only when
its input fingerprint matches and every recorded output still has the same
SHA-256 digest. Writes are atomic within a filesystem; locks are exclusive.
"""
import hashlib
import json
import os
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))


def fingerprint(value):
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def sha256_file(path, chunk_size=1024 * 1024):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_bytes(path, payload):
    """Write bytes via a same-directory temp file + fsync + atomic replace."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="." + target.name + ".",
                                     suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, target)
        try:
            dir_fd = os.open(str(target.parent), os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
    return target


def atomic_write_json(path, value):
    payload = (json.dumps(value, ensure_ascii=False, indent=2,
                           sort_keys=True) + "\n").encode("utf-8")
    return atomic_write_bytes(path, payload)


@contextmanager
def exclusive_run_lock(path):
    """Prevent two workers from mutating one run directory concurrently."""
    lock_path = Path(path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = None
    try:
        fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.write(fd, (json.dumps({"pid": os.getpid(), "created_at": utc_now()})
                      + "\n").encode("utf-8"))
        os.fsync(fd)
        yield
    except FileExistsError:
        raise RuntimeError("run is already locked: " + str(lock_path))
    finally:
        if fd is not None:
            os.close(fd)
            try:
                lock_path.unlink()
            except FileNotFoundError:
                pass


class RunState:
    """Durable state for one date/run; no implicit publication authority."""

    VERSION = 1

    def __init__(self, run_dir, run_id=None):
        self.run_dir = Path(run_dir)
        self.path = self.run_dir / "run-state.json"
        self.events_path = self.run_dir / "run-events.jsonl"
        self.run_dir.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
            if self.data.get("schema_version") != self.VERSION:
                raise ValueError("unsupported run-state schema version")
            if run_id and self.data.get("run_id") != run_id:
                raise ValueError("run ID does not match existing state")
        else:
            self.data = {
                "schema_version": self.VERSION,
                "run_id": run_id or uuid.uuid4().hex,
                "status": "running",
                "created_at": utc_now(),
                "updated_at": utc_now(),
                "stages": {},
                "source_health": {},
            }
            self.save()

    def save(self):
        self.data["updated_at"] = utc_now()
        atomic_write_json(self.path, self.data)

    def event(self, event, **fields):
        record = {"at": utc_now(), "run_id": self.data["run_id"],
                  "event": str(event), **fields}
        line = (canonical_json(record) + "\n").encode("utf-8")
        self.events_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(self.events_path), os.O_CREAT | os.O_APPEND | os.O_WRONLY,
                     0o600)
        try:
            os.write(fd, line)
            os.fsync(fd)
        finally:
            os.close(fd)
        return record

    def record_stage(self, name, status, inputs=None, outputs=None,
                     metrics=None, error=None):
        if status not in ("running", "complete", "failed", "skipped"):
            raise ValueError("invalid stage status: " + str(status))
        output_hashes = {}
        for item in outputs or []:
            path = Path(item)
            if not path.is_absolute():
                path = self.run_dir / path
            if path.is_file():
                output_hashes[str(path.resolve())] = sha256_file(path)
        previous = self.data["stages"].get(name, {})
        now = datetime.now(timezone.utc)
        now_text = now.isoformat(timespec="seconds")
        started_at = (now_text if status == "running"
                      else previous.get("started_at", now_text))
        duration_seconds = None
        if status in ("complete", "failed", "skipped"):
            try:
                started = datetime.fromisoformat(started_at)
                duration_seconds = max(0.0, (now - started).total_seconds())
            except (TypeError, ValueError):
                duration_seconds = None
        self.data["stages"][name] = {
            "status": status,
            "started_at": started_at,
            "updated_at": now_text,
            "duration_seconds": duration_seconds,
            "input_fingerprint": fingerprint(inputs or {}),
            "outputs": output_hashes,
            "metrics": metrics or {},
            "error": str(error) if error else "",
        }
        self.event("stage_" + status, stage=name, metrics=metrics or {},
                   duration_seconds=duration_seconds,
                   error=str(error) if error else "")
        self.save()

    def reusable(self, name, inputs=None):
        stage = self.data["stages"].get(name)
        if not stage or stage.get("status") != "complete":
            return False
        if stage.get("input_fingerprint") != fingerprint(inputs or {}):
            return False
        outputs = stage.get("outputs") or {}
        if not outputs:
            return False
        for path, expected in outputs.items():
            candidate = Path(path)
            if not candidate.is_file():
                return False
            try:
                if sha256_file(candidate) != expected:
                    return False
            except OSError:
                return False
        return True

    def update_source_health(self, source_id, **fields):
        current = self.data["source_health"].setdefault(str(source_id), {})
        current.update(fields)
        current["updated_at"] = utc_now()
        self.event("source_health_updated", source_id=str(source_id),
                   fields=sorted(fields))
        self.save()

    def finish(self, status="completed", **summary):
        if status not in ("completed", "partial", "failed", "not_run"):
            raise ValueError("invalid run status")
        self.data["status"] = status
        self.data["summary"] = summary
        self.data["finished_at"] = utc_now()
        self.event("run_finished", status=status, summary=summary)
        self.save()


def artifact_manifest(paths, base_dir=None):
    """Return a stable, path-sorted checksum manifest for reproducible exports."""
    base = Path(base_dir).resolve() if base_dir else None
    entries = []
    for raw in paths:
        path = Path(raw).resolve()
        if not path.is_file():
            raise FileNotFoundError(str(path))
        try:
            label = str(path.relative_to(base)) if base else path.name
        except ValueError:
            label = str(path)
        entries.append({"path": label, "sha256": sha256_file(path),
                        "bytes": path.stat().st_size})
    entries.sort(key=lambda row: row["path"])
    return {"schema_version": 1, "algorithm": "sha256",
            "artifacts": entries,
            "manifest_fingerprint": fingerprint(entries)}
