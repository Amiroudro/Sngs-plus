# Sarangsho Plus — Maximum Collection & All-Examination Architecture

**Status:** Proposed implementation specification; staged on a feature branch.  
**Decision:** Maximum collection strategy; all Bangladesh competitive-examination tracks.  
**Timezone:** Asia/Dhaka.  
**Editorial unit:** one deduplicated event with all permitted source contributions.  
**Publication:** unchanged human approval / existing publish gate; this document does not approve or publish editions.

## 1. Product decision

Sarangsho Plus is a Bangladesh-focused news-intelligence and examination-learning system. It is not a fixed-quota summariser.

“Maximum collection” means:

1. Discover every candidate article exposed by each configured and technically reachable route for the coverage window.
2. Continue pagination / sitemap traversal until the route is exhausted or a documented boundary is reached; do not stop after an arbitrary number of articles.
3. Retain every candidate record that can lawfully be retained under its current rights record.
4. Extract article bodies only when publisher-specific rights, route rules, robots policy, and technical access all permit the exact operation.
5. Deduplicate coverage into events without discarding source provenance.
6. Rank and display the most useful material first, while preserving the complete eligible event set in the research archive. Never silently truncate at the app's current 15-full-item daily-page limit.
7. Report unavailable, stale, blocked, disabled, metadata-only, out-of-window, duplicate and failed records explicitly.

This is not a promise that every publisher or every article on the internet will be captured. Coverage completeness is measured against the enabled source inventory and routes actually attempted.

“All examination coverage” means the content taxonomy and learning mapper support all listed tracks. It does not mean every story must generate a question for every examination. A track receives only evidence-supported material.

## 2. Verified baseline and constraints

Repository: `Amiroudro/Sngs-plus`, default branch `main`.

Existing v2 assets include:
- `engine-v2/step1_collect.py`: RSS, news sitemap, sitemap, section-page and Bing News discovery routes; URL and text deduplication; Asia/Dhaka date helper; robots checks; body extraction is a separate operation.
- `engine-v2/CONTRACTS.md`: ten-step article-to-edition contracts, app-format contract and 15-check publication gate.
- `engine-v2/rules/RULES.md`: editable topic rubric, glossary and Bangla style.
- `engine-v2/rights_registry.py`: fail-closed rights decision helpers for metadata, page metadata, article body and discovery hosts.
- `engine-v2/state/source_rights.json`: 55 publisher records; current production records are disabled/unapproved.
- `engine-v2/SOURCES.md`: 50-paper core candidate directory plus additional tiers; Level 1/2/3 source status and technical route notes.
- `engine-v2/run_v2_daily.py`: daily orchestration and stop-at-review/publish workflow.
- `engine-v2/publish_v2.py`: 15-check gate and approval-file requirement.

Important implementation gap to resolve before enabling publisher collection: the current `step1_collect.py` fetch helpers visibly enforce robots rules, but the collector's feed, page-metadata and body fetch paths do not call `rights_registry.py` decisions. The rights helper has separate unit tests; helper tests alone do not prove that every production fetch path is gated. `SOURCES.md` also explicitly records that the working collector did not enforce the registry at its 18 November note. Treat the integration as **not production-safe until end-to-end tests prove the gate**.

A second policy gap: `common.robots_allowed()` is documented in `CONTRACTS.md` as fail-open on robots fetch failure. Production collection must fail closed for an unknown robots decision, with an explicit audit status. A robots allow decision never overrides publisher rights.

The current app daily page allows at most 15 full items. Maximum collection must preserve the complete eligible set in a versioned archive/overflow contract and expose it through pagination or a complete research-book/archive view. The top 15 can remain the compact daily briefing; the remaining eligible stories must not disappear.

The existing v2 topic IDs and app contract must remain backward-compatible during migration. Do not modify frozen v1 files or rewrite historical published editions as part of this work.

## 3. Target architecture

### Engine A — Source & Rights Control Plane

Responsibilities:
- Load and schema-validate `SOURCES.md` inventory and `state/source_rights.json`.
- Maintain a stable source ID, publisher name, canonical domains, language, category coverage, tier, routes, route-health state, rights scopes, evidence URL/reference, reviewed/expiry dates and last successful check.
- Separate technical route health from legal/contractual permission.
- Evaluate each operation independently: discovery, metadata, page metadata, article body, automated processing, derivative summary, image URL handling and archival retention.
- Fail closed for missing, malformed, expired, overdue, ambiguous or unreviewed rights.
- Keep aggregator discovery permission separate from publisher-content permission. A Bing result can reveal a candidate URL; it does not license the publisher's metadata or article body.
- Provide a dry-run rights report and a reason code for every allow/deny decision.

Required source states:
- `candidate`, `disabled`, `enabled_metadata_only`, `enabled_page_metadata`, `enabled_body_processing`, `expired`, `review_required`, `route_blocked`, `route_stale`, `route_unavailable`.
- State is derived from separate fields; do not collapse route health and rights into one boolean.

### Engine B — Maximum Discovery & Collection

For every enabled source and approved discovery route:
1. Determine the exact rolling coverage interval: `[window_start_utc, window_end_utc)`, derived from one captured Asia/Dhaka run timestamp. Persist both UTC instants and Dhaka-local ISO timestamps with offsets.
2. Probe configured RSS, Atom, news sitemap, sitemap index/children, approved section pages and approved discovery providers.
3. Traverse all pages/children necessary to cover the interval; stop only when the route is exhausted, older than the start boundary with a documented ordering guarantee, rate-limited, blocked or technically failed.
4. Parse publication and update timestamps separately. Never infer a publication time from a sitemap lastmod or crawl time.
5. Store metadata only if metadata permission is approved. Do not fetch publisher page metadata unless page-metadata permission is approved. Do not fetch bodies unless body + automated-processing/derivative-use scope permits the requested operation.
6. Respect robots.txt, publisher terms, paywalls, login walls, access controls, rate limits and technical restrictions. No CAPTCHA circumvention, session sharing, proxy rotation to defeat blocks, paywall bypass or disguised access.
7. Record request outcomes and completeness: route attempted, pages traversed, item count, newest/oldest timestamp, last successful fetch, response class, robots decision, rights decision and failure reason.
8. Use bounded concurrency and per-host rate limits. “Maximum” means exhaustive within authorised route/window, not aggressive crawling.
9. Re-run a failed route only under documented retry/backoff policy; never silently retry a route marked blocked/challenged.
10. Store only permitted fields and short snippets/excerpts where allowed. Do not retain full copyrighted bodies by default; keep bodies ephemeral for processing where licence permits, unless archival retention is expressly licensed.

Candidate discovery must not imply a source is enabled. The 50-paper directory is a candidate inventory, not a rights grant.

### Engine C — Normalisation, Identity & Event Deduplication

Maintain separate entities:
- `article_record`: one publisher's article or permitted metadata record.
- `event_record`: one real-world event covered by one or more articles.
- `source_contribution`: provenance link between an article and an event.
- `fact_record`: one atomic claim with quote/official-source evidence, date, unit and status.
- `research_note`: derived, attributed study content.
- `exam_item`: question/answer mapped to facts, concepts and eligible exam tracks.

Rules:
- Canonicalise URLs without destroying meaningful query parameters; remove known tracking parameters only.
- Deduplicate exact canonical URLs first, then near-duplicate headlines and summaries with language-aware similarity, dates, names and numeric agreement.
- Do not merge events merely because they share keywords, people or institutions.
- Preserve every permitted publisher headline, publisher, URL, publication/update timestamp, language, source status and rights status after event clustering.
- Distinguish a republication, syndicated copy, follow-up development and genuinely separate event.
- Keep merge/split decisions explainable and reversible. Low-confidence clusters go to review.
- Event identity must be stable across daily runs so cumulative timelines can update the same event without inventing IDs.

### Engine D — Verification & Editorial Intelligence

For each selected event:
- Classify each statement as reported fact, official claim, allegation, analysis, opinion or AI-authored background.
- Verify important dates, names, quantities, units, policy decisions and legal references against primary sources where available.
- Record exact source URL, title, publisher/institution, publication date, access date, relevant quote or dataset/table identifier, and verification outcome.
- Preserve disagreements. Do not average incompatible figures or silently choose one.
- Distinguish event date, publication date, update date and data reference period.
- Score exam relevance 0–10 with a short, auditable reason. Score is based on institutional significance, policy/legal/economic relevance, durable syllabus value, Bangladesh connection and factual strength, not publisher prominence or cluster size.
- Keep opinions out of factual news notes; label them if included in a clearly separate opinion slot.
- Research background only from lawful, reliable sources. Every material external fact must have a source reference and access date.

### Engine E — All-Examination Knowledge Mapper

Use a configurable track registry, not hard-coded scattered conditionals.

Initial examination tracks:
1. BCS Preliminary.
2. BCS Written.
3. BCS Viva / institutional and current-affairs briefing.
4. Bangladesh Bank officer and assistant director recruitment.
5. State-owned / specialised bank recruitment.
6. General government recruitment (ministries, departments, directorates, autonomous bodies).
7. Primary assistant teacher recruitment.
8. NTRCA teacher registration and recruitment.
9. Public Service Commission non-cadre recruitment.
10. Judicial Service / BJS and law-oriented recruitment.
11. University, college and public-institution recruitment.
12. Defence, law-enforcement and uniformed-service recruitment.
13. Public corporation / regulator / authority recruitment.
14. Other Bangladesh competitive examinations added through configuration.

Shared subject taxonomy:
- Bangladesh affairs: history, liberation war, constitution, government, parliament, judiciary, elections, administration, local government, national institutions and culture.
- International affairs: countries, capitals, geography, organisations, treaties, conflicts, diplomacy, global development and Bangladesh relations.
- Economy and banking: macroeconomics, fiscal policy, monetary policy, banking, financial markets, trade, budget, taxation, reserves, remittance, poverty, labour and development.
- General science, ICT, AI, cybersecurity, mathematics, statistics and analytical reasoning.
- Environment, climate, disaster risk, agriculture, food security, water and energy.
- Health, education, social development, gender, population and human rights.
- Law, governance, ethics, public administration and institutional processes.
- English language, vocabulary, grammar, comprehension, translation and composition.
- Bangla language, grammar, literature and composition.
- Quantitative aptitude, data interpretation, logical reasoning and general mental ability.
- Subject-specific law, accounting, finance, economics, education, science and technical topics where an exam track requires them.

Mapping rules:
- Each event may map to zero or more relevant tracks and subjects.
- A story is not forced into every exam track.
- Each generated question must cite its source fact/concept and have a defensible answer.
- Distinguish current-affairs questions from static syllabus questions and mixed application questions.
- Avoid predictions and fabricated “common questions.”
- Keep exam-specific difficulty, question style, marks/time format and syllabus version configurable.
- Provide track-specific daily challenge sets and a common cross-track set.
- For English vocabulary, include Bangla pronunciation, part of speech, meaning, definition, genuine synonyms/antonyms only when defensible, collocations and an original example. Do not invent an antonym to fill a field.

### Engine F — Complete Edition, Archive & App Delivery

Keep the existing v2 app contract stable during migration. Add a versioned research-archive contract:
- `edition_manifest`: edition ID, schema version, timezone, exact coverage start/end, generated timestamp, source coverage audit, collection statistics, relevance distribution, validation status and publication status.
- `articles[]`: permitted source article records and metadata status.
- `events[]`: stable event IDs, relevance, category, three-level Bangla summaries, verified facts, background notes, timelines, source contributions and uncertainty flags.
- `exam_tracks[]`: track ID, mapped stories/concepts, questions, answer explanations and written prompts.
- `source_refs[]`: title, publisher/institution, URL, publication date, access date, access status and rights scope.
- `audit[]`: every stage's counts, exclusions, errors, warnings and test references.
- `approval`: draft/reviewed/approved/published states, reviewer identity and timestamps; AI cannot set human approval.

Presentation:
- Compact daily briefing may show the top 15 items to preserve the current page contract.
- Complete archive must contain all eligible selected events, discoverable through pagination/search/topic/track filters and included in the research book.
- Every omitted-from-briefing item remains in the archive with its reason/rank.
- PDF, Markdown and JSON exports must be generated from the same validated edition data.
- If there are zero eligible stories, publish a complete quiet-period report with the coverage audit and zero counts, not invented filler.
- Keep all output staged until the existing 15/15 gate and required human approval are satisfied. No direct writes to live indexes from collection or conversion steps.

## 4. Collection policy and operational targets

No fixed article quota. The engine must exhaust the permitted source routes for the configured 24-hour interval, subject to publisher rate limits and technical boundaries.

Required counts in every run:
- candidate URLs discovered;
- candidate metadata records allowed / denied / pending;
- pages/feeds attempted, succeeded, blocked, stale or unavailable;
- article bodies attempted / extracted / denied / failed;
- unique article records;
- unique event clusters;
- merged source contributions;
- primary-source verification attempts and outcomes;
- relevance distribution (0–1, 2–4, 5–7, 8–10);
- story count per exam track;
- archive count vs briefing count;
- out-of-window, duplicate, malformed, rights-denied and robots-denied records.

Completeness is expressed as:
- `complete`: every enabled route was exhausted for the interval or stopped at a documented older-than-window boundary;
- `partial`: one or more enabled routes failed, timed out, were blocked, or could not be exhausted;
- `not_run`: no authorised publisher collection route was available.

Do not report “all 50 publishers checked” unless each of the 50 has an individual route-attempt record. Candidate sources that are disabled must be counted as disabled, not checked.

## 5. Security, rights and reliability requirements (release blockers)

P0:
- Integrate `rights_registry.py` into every production fetch path: feed metadata, sitemap metadata, section/page metadata, slug-title resolution, body extraction, image metadata and any third-party discovery route.
- Rights decision must happen before network fetch. Unknown publisher/domain, invalid registry, missing evidence, expired permission, overdue review or unapproved scope means deny.
- For each fetch, verify the specific operation's scope before network I/O. Machine-readable allow-lists are mandatory: `metadata_fields` must explicitly include `title` and `published_at`; `page_metadata_fields` must include `title`; image extraction requires a separate approved `image_metadata_status`, `image_metadata_fields` containing `og:image`, evidence and review dates.
- Automated processing requires an explicit `automated_processing_uses` entry for the requested operation (currently `metadata_collection`, `page_metadata_extraction`, `body_extraction`, or `image_metadata_extraction`). A free-text scope or body licence alone is not a substitute for an operation grant.
- Body permission alone does not automatically grant derivative-summary, AI processing, training, republication, image downloading or permanent storage rights.
- Separate `discovery_host_allowed` from publisher-content permission. Discovery provider results are candidate URLs only and each publisher URL must pass its own registry decision.
- Robots uncertainty, malformed policy and fetch failure fail closed. Run reports distinguish `robots_unknown` (policy retrieval failed) from `robots_denied` (policy disallows the path); never treat unknown as allowed.
- Respect paywalls, login walls, bot challenges, access restrictions and publisher rate limits. Cross-host redirects, HTTPS downgrades, and redirects into login/paywall/challenge paths are blocked. No bypass.
- The shared HTTP transport rejects non-HTTP(S), credentials in URLs, non-standard ports, localhost/private/reserved IPs and mixed public/private DNS answers. It pins validated DNS results to the socket, preserves TLS hostname verification, disables environment proxies, and revalidates each same-host redirect hop.
- Do not collect or store personal/sensitive data beyond what is necessary for the news record.
- Use request timeouts, bounded retries, per-host concurrency and response-size limits.
- Keep secrets out of repository and logs.

P1:
- Atomic writes, resumable run checkpoints, idempotent reruns and deterministic outputs.
- Persist source last-success and route health without masking stale sources.
- Schema versioning and migrations.
- Observability: structured logs, run IDs, per-stage timings and actionable failure reasons.
- Regression fixtures for Bangla/English mixed headlines, Unicode normalization, dates, units, syndicated copies and numeric conflicts.
- Reproducible exports and checksums tying PDF/Markdown/JSON to the same edition manifest.

## 6. Acceptance test plan

A release is accepted only when all P0 tests pass, the full regression suite passes, and a real authorised dry-run demonstrates collection. Unit tests of helper functions alone are insufficient.

### A. Rights and robots integration

| ID | Test | Expected result |
|---|---|---|
| R-01 | Source missing from registry | No publisher URL fetch; deny logged. |
| R-02 | `source_enabled=false` | No fetch even if metadata/body fields say approved. |
| R-03 | Metadata pending/not approved | Feed/sitemap metadata not retained or processed. |
| R-04 | Metadata approved, page metadata pending | Feed metadata allowed within scope; article page not fetched. |
| R-05 | Body not permitted | Body fetch count remains zero. |
| R-06 | Body licensed but automated processing scope absent | No body extraction/AI processing. |
| R-07 | Licence expired or review overdue | Deny before request. |
| R-08 | Permission scope does not match operation/domain/route | Deny with exact reason. |
| R-09 | Rights registry malformed or unavailable | Run stops safely before publisher fetch. |
| R-10 | Bing/discovery host allowed but publisher disabled | Candidate URL may be logged only as permitted discovery metadata; publisher content fetch denied. |
| R-11 | Robots disallow | No fetch; denied status recorded. |
| R-12 | Robots fetch timeout/parse failure | Fail closed; no publisher fetch. |
| R-13 | Redirect reaches blocked/paywalled/login/challenge page | Stop; do not bypass; record restricted/unavailable. |
| R-14 | Every fetch helper is instrumented | Integration test proves no network request can occur without a matching rights + robots decision. |

### B. Maximum collection and time window

| ID | Test | Expected result |
|---|---|---|
| C-01 | 24-hour boundary, item exactly at start | Included if interval is defined inclusive at start. |
| C-02 | Item exactly at end | Excluded by half-open interval. |
| C-03 | UTC timestamp converted to Dhaka | Correct local date/time and offset stored. |
| C-04 | Publication date missing, sitemap lastmod present | Do not relabel lastmod as publication time; timestamp confidence flagged. |
| C-05 | Updated article with original and update timestamps | Both preserved; inclusion reason explicit. |
| C-06 | Paginated feed has more than 1,000 candidates | Traverse all permitted pages; no arbitrary 1,000-item cap. |
| C-07 | Sitemap index has many children | Process every in-window child within route/rate policy. |
| C-08 | Feed is chronologically ordered and older than start boundary reached | Stop with documented boundary evidence. |
| C-09 | Feed is unordered or ordering cannot be proven | Continue traversal until exhaustion or mark partial. |
| C-10 | One source times out | Continue other sources; run marked partial with source-specific error. |
| C-11 | Rerun same date/window | Idempotent records and stable event IDs; no duplicate events. |
| C-12 | Quiet period | Complete report with zero events and full coverage audit. |
| C-13 | Candidate source disabled | Count as disabled, not checked or collected. |
| C-14 | 50 candidate sources with only a subset enabled | Per-source accounting; never claim all 50 checked. |

### C. Deduplication, provenance and verification

| ID | Test | Expected result |
|---|---|---|
| D-01 | Same URL with tracking parameters | One article record; canonical URL retained. |
| D-02 | Same event, three publishers | One event, three permitted source contributions. |
| D-03 | Similar headlines, different dates/events | Separate events unless evidence supports merge. |
| D-04 | Follow-up development to an existing event | Linked timeline update, not accidental duplicate deletion. |
| D-05 | Bangla/English syndicated versions | Cross-language event cluster; original headlines and languages preserved. |
| D-06 | Different figures across sources | Both values retained with attribution and discrepancy flag. |
| D-07 | AI background claim without external source | Label as AI-authored background; exclude from verified facts. |
| D-08 | Fact without exact source quote or official evidence | Mark unverified; do not feed into exam question. |
| D-09 | Stable event IDs across daily runs | Same continuing event updates the same ID. |
| D-10 | Low-confidence cluster | Review queue; no irreversible auto-merge. |

### D. Exam coverage and learning quality

| ID | Test | Expected result |
|---|---|---|
| E-01 | Story maps to BCS and Bank only | Only those tracks receive it; no forced all-track mapping. |
| E-02 | Story maps to no exam syllabus | Retained in archive if relevant; no fabricated learning. |
| E-03 | Every configured track | Track registry loads and has schema/fixture coverage. |
| E-04 | MCQ generation | Four plausible same-type options, one defensible answer, evidence link and explanation. |
| E-05 | Correct option position | Engine stores canonical answer; app randomisation tested without answer mismatch. |
| E-06 | Unsupported question | Rejected by validation. |
| E-07 | Vocabulary antonym unavailable | Empty/explicitly unavailable; never invented. |
| E-08 | Written prompt | Only emitted when source facts support an analytical response. |
| E-09 | Track syllabus version changes | Questions carry syllabus/version metadata. |
| E-10 | Cross-track shared concept | One canonical concept may be reused with track-specific framing and difficulty. |

### E. Archive, app contract and publishing safety

| ID | Test | Expected result |
|---|---|---|
| P-01 | More than 15 selected events | Top 15 in compact briefing; all selected events in archive and PDF. |
| P-02 | Archive pagination | No event lost or duplicated across pages. |
| P-03 | JSON/Markdown/PDF export | All derive from same edition manifest and event set. |
| P-04 | Missing story IDs | No invented IDs; sidecar mapping marked pending. |
| P-05 | Translation status | AI output remains draft/pending review. |
| P-06 | Human approval missing | Publish command refuses; indexes unchanged. |
| P-07 | Gate below 15/15 | Publish command refuses; indexes unchanged. |
| P-08 | Repeated publish attempt | Duplicate edition refused. |
| P-09 | Quiet-period edition | Zero-story report still validates without filler. |
| P-10 | App compatibility | Existing v2 clients continue reading current contract during migration. |
| P-11 | Checksums | PDF/Markdown/JSON manifest hashes match the staged source data. |
| P-12 | Live index | Changes only after authorised publish flow succeeds. |

### F. Performance and operational tests

- Load fixture: 5,000 candidate metadata records across 55 source records, mixed Bangla/English, duplicates and failed routes.
- Stress fixture: 20,000 candidate URLs with bounded concurrency; no arbitrary candidate cap, no unbounded memory growth.
- Retry fixture: transient 429/5xx/timeouts respect Retry-After and per-host backoff; challenge/403/robots deny is not bypassed.
- Recovery fixture: terminate after each stage and resume without duplicate records or altered event IDs.
- Determinism fixture: same inputs, same code/rules/schema version produce the same event grouping, relevance and exports except explicit generated timestamps.
- Runtime budget: measured and reported, not used to silently truncate. If a run exceeds its configured budget, checkpoint and mark partial with remaining routes/items.

## 7. Rollout sequence

### Phase 0 — Safety first (P0)
1. Add integration tests around every collector network call.
2. Wire rights decisions before all metadata/page/body requests.
3. Make robots unknown fail closed.
4. Add operation-level scope and explicit reason codes.
5. Prove disabled-source fixture results in zero publisher requests.

**Exit gate:** R-01 through R-14 pass.

### Phase 1 — Exhaustive discovery
1. Add route pagination and sitemap-child traversal with checkpoints.
2. Implement exact rolling 24-hour interval.
3. Add per-source completeness accounting and route health.
4. Run dry collection only on explicitly enabled test/authorised sources.

**Exit gate:** C-01 through C-14 pass on synthetic fixtures and one real authorised route.

### Phase 2 — Event and fact intelligence
1. Separate article, event, source contribution and fact records.
2. Improve multilingual event clustering and merge/split review.
3. Add source conflict records and primary-source verification.
4. Preserve stable event IDs across runs.

**Exit gate:** D-01 through D-10 pass.

### Phase 3 — All-examination mapper
1. Add versioned examination-track registry.
2. Add syllabus-to-topic mapping and track-specific question styles.
3. Build evidence-linked MCQ, written prompt and vocabulary validators.
4. Add separate track-level daily challenge outputs.

**Exit gate:** E-01 through E-10 pass.

### Phase 4 — Complete archive and book
1. Add versioned archive schema and preserve existing app contract.
2. Implement top-15 briefing plus complete archive pagination.
3. Generate Bangla-first PDF, Markdown and JSON from one manifest.
4. Add content checksums and source register.

**Exit gate:** P-01 through P-12 pass.

### Phase 5 — Controlled activation
1. Rights owner records evidence, scopes, review dates and enables each publisher individually.
2. Run route-health checks and rights dry-run.
3. Run several consecutive real dry-runs; compare candidate counts, route completeness, event clusters and editorial quality.
4. Human editorial review and existing publication gate remain mandatory.
5. Update external cron only after the v2 command, environment, permissions and schedule are independently verified.

No bulk-enabling the 50-paper candidate list. No automatic approval changes. No v1 modifications.

## 8. Definition of done

Maximum-collection/all-exam architecture is production-ready only when:
- every collection route is rights-gated and robots fail-closed;
- every enabled source has per-run completeness evidence;
- all candidate records are accounted for without arbitrary caps;
- every event retains permitted source provenance and stable identity;
- conflicts and unknowns are visible;
- all examination tracks are configurable and covered by tests;
- the compact briefing and complete archive preserve every selected story;
- all exports derive from one validated manifest;
- all P0 acceptance tests and full regression tests pass;
- a real authorised dry-run completes with an auditable coverage report;
- the existing human approval and publish controls remain intact.

Until those conditions pass, the system must label collection as partial or not run and must not claim production readiness.
