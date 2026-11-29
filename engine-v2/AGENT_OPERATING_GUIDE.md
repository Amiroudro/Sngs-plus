# Agent Operating Guide

This file is the hand-off contract for any AI agent or developer continuing Engine v2.

## Start here

1. Read `MAXIMUM_COLLECTION_ARCHITECTURE.md` for the target system and acceptance criteria.
2. Read `CONTRACTS.md` and `rules/RULES.md` before changing pipeline behaviour.
3. Read this guide, then inspect the current Git branch and working tree.
4. Read `state/source_rights.json` and `rights_registry.py` before running any collector.
5. Run the test suite before and after each change.

## Safety invariants

- Never edit frozen v1 code, historical published editions, the live app, or publication indexes as part of engine development.
- Never enable a publisher or infer permission from public accessibility, RSS availability, a third-party feed directory, or robots.txt.
- The rights registry is the authority for publisher metadata, page metadata, image metadata, body processing, and automated processing scopes.
- Metadata permission must explicitly list `metadata_fields: ["title", "published_at"]`; page metadata must list `page_metadata_fields: ["title"]`; image metadata needs its own approved status, evidence, and `image_metadata_fields: ["og:image"]`.
- Each automated operation must be present in `automated_processing_uses`: `metadata_collection`, `page_metadata_extraction`, `body_extraction`, or `image_metadata_extraction`. Free-text scope notes alone do not authorise a fetch.
- The shared transport pins DNS results to the socket, validates every redirect hop, disables proxies, rejects non-public IPs and caps response bodies at 20 MiB.
- Unknown, malformed, expired, unreviewed, or scope-mismatched permissions must fail closed.
- Robots policy retrieval failure must fail closed. Never bypass robots rules, paywalls, logins, CAPTCHAs, challenges, rate limits, or access controls.
- Discovery-provider permission is not publisher-content permission. Every returned publisher URL must pass its own rights decision.
- Bangla output and publication approval remain subject to the explicit human review workflow. Never fabricate approval files.
- Do not claim a source was checked unless a run report records its attempted route and outcome.

## Local setup and tests

Use Python 3.10 or later. Engine runtime dependencies should remain standard-library-only unless an architecture decision documents and tests a dependency.

From the repository root:

```bash
python -m unittest discover -s engine-v2/tests -v
python engine-v2/step1_collect.py --check
python engine-v2/run_v2.py --help
python engine-v2/publish_v2.py --help
```

A normal collection run can produce zero publisher articles while all source permissions are pending or disabled. That is the correct safe outcome, not a reason to loosen the registry.

## Change protocol

- Work on a feature branch. Do not push implementation directly to `main`.
- Inspect callers and data contracts before changing a function signature or JSON shape.
- Add a regression test for every bug and every security boundary.
- Keep operations idempotent and resumable. Persist explicit coverage states and failure reasons.
- Keep source provenance and stable identifiers through every pipeline stage.
- Run tests, syntax checks, and a dry run. Report exact commands, results, and limitations.
- Never describe an unrun test as passing.
- Do not publish or alter the live index without the authorised release workflow and its human approval.

## Handoff checklist

A new agent should report: current branch and commit; files changed; tests actually run; known failures; rights status; whether any real source requests occurred; whether a dry-run was performed; and the exact next unfinished acceptance-test group.
