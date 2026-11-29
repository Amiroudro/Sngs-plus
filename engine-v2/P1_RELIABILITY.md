# P1 Reliability Layer

This layer is independent of the publisher rights registry and human
publication approval. A checkpoint never grants collection permission
and never authorises publication.

## Guarantees

- Run state, pipeline JSON, staged conversion JSON/Markdown, and published JSON artifacts are written through same-directory temporary files,
  flushed, fsynced, and atomically replaced.
- A per-run exclusive lock prevents two workers from mutating one run at once.
  A stale lock is intentionally not auto-deleted; an operator must verify that
  its process is dead before removing it.
- Stage checkpoints store a canonical input fingerprint and SHA-256 hashes for
  every output. A stage is reusable only when status is complete, inputs match,
  and all outputs still exist and match their hashes.
- Run events are append-only JSON Lines with UTC timestamps and run IDs.
- Source-health state is keyed by stable source ID and updated incrementally.
  Missing/stale/blocked sources remain visible rather than being reset to healthy.
- Export manifests sort paths and hash each artifact, so PDF/Markdown/JSON
  outputs can be tied to one reproducible set of bytes.

## Integration contract

The daily orchestrator now takes an exclusive per-run lock and exposes `--resume`. The v2 pipeline resumes Steps 1-3 only when each checkpoint's output hashes and complete input fingerprints still match. Collection fingerprints include date, collector code, rights-policy code, shared transport code, source-state, source inventory, and rights ledger. Prefilter and decision fingerprints include their code, rules and input artifact hashes. Any mismatch recomputes that stage. Source-route outcomes are copied into persistent source-health state. The pipeline persists per-stage status, input fingerprints, output hashes, metrics and elapsed duration for prefilter, decisions, Step 5, page build, questions, SRS, vocabulary and final edition build. Pipeline JSON writes are atomic. After conversion and export, the daily orchestrator writes one deterministic manifest over the complete run output, including staged JSON, Markdown, XLSX and PDF artifacts, with per-file SHA-256 checksums. A lock collision exits before mutating the run. The record distinguishes completion at the human-review gate from an approved publication.

run_state.py exposes RunState, exclusive_run_lock, atomic_write_json,
artifact_manifest, fingerprint, and sha256_file. Only Step 1 is currently
resumable automatically. Steps 2-10 are rebuilt on resume and their completion
states are recorded for diagnosis; they are not independently skipped. A
missing or changed Step 1 output, changed collector/transport code, or changed
rights ledger forces collection again. The body-fetch stage is always rebuilt,
so body rights and robots decisions are reevaluated. Never use a checkpoint
to skip a rights decision or reuse a network response after its permission
scope has changed.

## Operational recovery

1. Inspect run-state.json and the last lines of run-events.jsonl.
2. Confirm no worker still owns run.lock; do not delete a live lock.
3. Re-run with the same input fingerprint. Only verified completed stages
   qualify for reuse.
4. If an output hash differs, rerun that stage and all dependent stages.
5. Human review and the existing publish gate remain mandatory.
