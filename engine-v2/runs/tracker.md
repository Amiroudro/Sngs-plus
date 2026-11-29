# Sarangsho Plus — v2 7-day correctness tracker

Target: **7 correct consecutive v2 editions** (CONTRACTS.md gate).
A v2 edition counts as correct only if it was published after
passing the full 15-check v2 gate with no failures.

The v1 run closed at **7/7 — TARGET REACHED** (Editions 9–15 Nov
2026, each 17/17, Edition 9 on 2026-11-15). The count reset to **0**
at the first v2 edition (Edition 11, 2026-11-17, Rudro's rule
2026-11-15, "other thing do yourself"): the first v2 edition is
v2 Day 1 and makes the v2 run 1/7. The v1 tracker
(`engine/runs/tracker.md`) is untouched by v2 publishes — v2 rows
go here, and `publish_v2.py --publish` sets
`correct_consecutive_editions` / `correct_rule` in both index.json
files (1 at the first v2 edition, +1 per later v2 edition).

| # | Date | Collected | Events | Kept | Borderline | Stories | Words | Phrases | MCQs | Review | Status | Notes |
|---|------|-----------|--------|------|------------|---------|-------|---------|------|--------|--------|-------|

| 1 | 2026-11-17 | 1674 | 1674 | 147 | 353 | 15/15 | 20/20 | 10/10 | 25/25 | 15/15 | **Published** | v2 edition (engine v2). Gate 15/15, approved by auto-15/15 (Rudro's rule 2026-11-15). Events = collected (v2 has no separate event step); Kept = Step 3 keep, Borderline = Step 3 maybe. Correct v2 edition 1/7 (first v2 edition; tracker reset to 0 at this edition). |
| 2 | 2026-11-21 | 1587 | 1587 | 185 | 342 | 15/15 | 20/20 | 10/10 | 25/25 | 15/15 | **Published** | v2 edition (engine v2). Gate 15/15, approved by auto-15/15 (Rudro's rule 2026-11-15). Events = collected (v2 has no separate event step); Kept = Step 3 keep, Borderline = Step 3 maybe. Correct v2 edition 2/7. |
| 3 | 2026-11-22 | 1462 | 1462 | 130 | 313 | 15/15 | 20/20 | 10/10 | 25/25 | 15/15 | **Published** | v2 edition (engine v2). Gate 15/15, approved by auto-15/15 (Rudro's rule 2026-11-15). Events = collected (v2 has no separate event step); Kept = Step 3 keep, Borderline = Step 3 maybe. Correct v2 edition 3/7. |
| 4 | 2026-11-23 | 1563 | 1563 | 116 | 319 | 15/15 | 20/20 | 10/10 | 25/25 | 15/15 | **Published** | v2 edition (engine v2). Gate 15/15, approved by auto-15/15 (Rudro's rule 2026-11-15). Events = collected (v2 has no separate event step); Kept = Step 3 keep, Borderline = Step 3 maybe. Correct v2 edition 4/7. |
| 5 | 2026-11-24 | 1637 | 1637 | 125 | 340 | 15/15 | 20/20 | 10/10 | 25/25 | 15/15 | **Published** | v2 edition (engine v2). Gate 15/15, approved by auto-15/15 (Rudro's rule 2026-11-15). Events = collected (v2 has no separate event step); Kept = Step 3 keep, Borderline = Step 3 maybe. Correct v2 edition 5/7. |
**Correct consecutive editions so far: 5 / 7.**
