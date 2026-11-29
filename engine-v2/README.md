# Engine v2 inside Sarangsho Plus

This directory contains the source modules imported from the standalone
Amiroudro/Engine repository. The canonical editorial rules and vocabulary
bank are stored in rules/, matching the paths expected by the code.

## Status

This is an integration branch, not a live publishing deployment. The
published-edition API and Astro Today page are connected, but Engine output
is not yet imported into the application database or automatically scheduled.
The imported 15 November 2026 run is a historical dry-run, not a live feed.

## Runtime

Requires Python 3.11+ and uses the Python standard library.

From the repository root:

```bash
python3 engine-v2/rules_loader.py
python3 engine-v2/run_v2.py --help
python3 engine-v2/run_v2_daily.py --help
python3 engine-v2/tests/test_robots_policy.py
python3 engine-v2/tests/test_rights_registry.py
python3 engine-v2/tests/test_rights_sync.py
python3 engine-v2/sync_rights_registry.py --db database/sarangsho.db
```

The orchestrator writes generated material under engine-v2/runs/<date>/.
Conversion writes to a staging directory. Publishing is a separate,
human-approved action; browser/GitHub sync is separate again.

## Publisher rights registry

The operational collector policy is in:

- rights_registry.py
- state/source_rights.json

The registry denies unknown or DB-disabled publishers by default. Direct
publisher feed and sitemap routes require an explicitly enabled source,
approved metadata scope/evidence, a current dated review and separate
automated-processing permission. Bing and Google News may be used only as discovery
inputs; each resulting publisher URL is checked against the registry.
Article-page headline extraction requires separate page-metadata permission
and automated-processing approval. Article-body fetching requires a current
licence with explicit scope/evidence and automated-processing approval. Robots rules are enforced independently, and robots.txt fetch
failures are fail-closed.

The 16 November 2026 source audit now has domain leads for all 50 candidates.
Sonali Sangbad's homepage is identified, but its feed and reuse rights remain
unverified. The registry includes aliases
and BSS/UNB. Third-party feed-verification claims are discovery leads, not
publisher permission. All metadata and page-metadata statuses remain pending. Automated-processing status is pending or restricted for flagged sources; article-body processing remains not permitted.
No publisher is enabled.

SQLite source_rights_reviews is the review ledger. Run sync_rights_registry.py
with --db to preview the latest DB-to-JSON changes; add --write only after
reviewing the report. This is a manual, one-way sync, not a scheduled process.
The tool updates both the rights registry and route audit ledger. Record approvals in the DB ledger and do not edit approved JSON entries by hand.

## Important limitations before production

- The source collector has a small set of hard-coded publisher routes and
  aggregator discovery queries. It does not provide 50 direct publisher feeds.
- Some sites are blocked or inaccessible from the test environment. Do not
  bypass robots.txt, paywalls, logins or technical access controls.
- Public RSS availability does not itself grant a right to reuse article
  bodies, generate derivative summaries or redistribute content.
- The current relevance rubric is 0–3. The app editorial standard requires
  0–10; the separate schema exists but is not yet calibrated or populated.
- Bangla-origin articles need genuine English translation before they can be
  shown in English mode. The current glossary-based rendering is insufficient.
- Vocabulary enrichment is incomplete for new headwords.
- Step 5 checks traceability to the article; this is not independent
  corroboration. Important claims need a separate primary-source check.
- The publishing gate references the legacy edition validator under tools/,
  which has not yet been imported into this repository.
- Kept stories without an authorised/fetchable body are preserved in a metadata-only archive, without RSS excerpts or generated study content.
- No live sources are enabled in the app database. No output is auto-published.

Do not mark an edition live until the editorial fixes, integration tests,
validator, rights review and human approval are complete.

## Exam-first replay

Prepare a blank review worksheet from the retained files. Review it against
the source evidence and the exam references before running the replay.

```bash
python3 engine-v2/prepare_study_review.py --date 2026-11-29 --run-dir /path/to/retained-run --published-editions editions --output /path/to/reviewed.json
```

The worksheet records SHA-256 hashes of its run inputs. A replay rejects
changed inputs and rechecks vocabulary against the canonical published
index. Use a new scratch output directory for each comparison.

```bash
python3 engine-v2/replay_study_edition.py --date 2026-11-29 \
  --run-dir /path/to/retained-run --assessments /path/to/reviewed.json \
  --published-editions /path/to/published/editions --output /path/to/new-scratch-output
```

The assessment JSON contains `edition_date`, `editorial` (URL plus evidence
and Bangla review decisions), `stories` (original run IDs and completed
assessments), `published_headwords`, and `vocabulary` (reviewed base forms
with their article URLs and examples). Each selected story and editorial supplies
`prose.en` and `prose.bn`, each with `headline`, `one_liner`, `summary`, and
`why_it_matters`. The converter checks the supplied gists using its normal
language and sentence rules. The staged overlay still requires approval.
The field names and rubric are defined
in `study_selection.py`. Use only verified past-paper references. Step 10
retains its fresh matched word pool so the editor can qualify words beyond
the legacy top 20.

The replay writes `study-selection.json` before conversion. A shortfall
returns a nonzero exit code and leaves the review report. Successful
conversion writes a draft package under the scratch directory for inspection.
The replay does not contact publishers, approve translations or publish files.

## Approval for the exact edition package

After the 15-check gate, inspect the staged English edition and Bangla
overlay. The report contains `package_sha256`. The editor's approval JSON
for that edition must carry `approved: true`, `claims_reviewed: true`,
`mcqs_reviewed: true`, `bangla_reviewed: true`, a named `reviewer`, and the
same `package_sha256`. If the package changes,
run the gate again and review the new version before issuing approval.

A published v1 delivery contract records the reviewed package digest and
the canonical Bangla checksum. The edition importer verifies that checksum
and carries the approved overlay into the app bundle byte for byte.

The release gate validates the staged edition date against the full rule
set. Running `python3 tools/validate_editions.py` from the repository
still audits the whole archive, including older published editions.

## Parallel collection

Start a scratch run from a checked-out Git commit and the canonical
published-editions archive.

```bash
python3 engine-v2/parallel_edition.py --date 2026-11-29 --published-editions /path/to/published/editions --output /path/to/new-scratch-output
```

`parallel-run.json` records the revision, publisher access decisions and
pipeline result. Collection starts only when at least one publisher allows
both metadata and body processing. A completed run prepares the worksheet
for editorial review. The scratch run has no publication step.
