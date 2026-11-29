# Nirjas Collector

One job only: **collect today's news automatically, free, with no manual
paste needed.** Standalone, stdlib-only Python. No API key, no paid
service, no competitor API.

## Why this name

It is the project's collector, and nothing else — the name says the one
job it does, so there is no confusion with the daily engine
(`engine/run_daily.py`, which calls it) or the reader app.

## Usage

```bash
python3 collect.py --date 2026-11-08 [--bodies] [--out DIR]
python3 collect.py --check [--date YYYY-MM-DD]   # freshness report only
python3 collect.py --sources                    # list routes + status
```

Output (same shape as the old `engine/collect.py`, so the rest of the
pipeline works unchanged):

```
engine/runs/<date>/articles-<date>.json    {"date", "collected", "articles": [...]}
engine/runs/<date>/freshness-<date>.json   {"date", "sources", "paste_file_found",
                                            "paste_count", "dropped_stale"}
```

Each article: `title`, `url`, `source`, `section`, `published`,
`summary`, `found_via` (`bing` / `google-news` / `rss` / `paste` /
`editorial` — editorial routes added 2026-11-11, audit Fix 2),
plus `body_text` / `body_error` with `--bodies` (bodies are fetched
for direct URLs only).

## Routes — verified live 2026-11-07 (evening, Asia/Dhaka)

Verified by the author on 2026-11-07 with full date distributions
(see `ROUTES.md` for the raw numbers). Re-verify anytime with
`collect.py --check`.

| Route | Method | Result (7 Nov 2026) | Verdict |
|---|---|---|---|
| Bing News RSS — `Bangladesh` | RSS | 12 items; 4× 7 Nov, 5× 6 Nov; direct publisher URLs | **Primary** |
| Bing News RSS — `site:thedailystar.net` | RSS | 11 items; 10× 6 Nov; direct Daily Star URLs | **Primary** |
| Bing News RSS — economy / politics / bank / education+jobs, site: TBS / Dhaka Tribune / FE / Prothom Alo | RSS | same mechanism, direct URLs | **Primary** |
| Google News RSS — `Bangladesh` | RSS | 100 items; 79× 7 Nov, latest 15:59 UTC | **Discovery** |
| Google News RSS — economy / politics / bank / education+jobs | RSS | 3–12 items dated 7 Nov each | **Discovery** |
| Google News RSS — site: Daily Star / TBS / Dhaka Tribune / FE | RSS | 3–42 items dated 7 Nov each (Dhaka Tribune 42) | **Discovery** |
| Prothom Alo English `/feed` | RSS | 10 items, all 7 Nov, latest 15:41 UTC, direct URLs | **Primary** |
| Editorial Bing RSS — `site:thedailystar.net/opinion`, `site:en.prothomalo.com/opinion`, `site:tbsnews.net/thoughts`, `site:thefinancialexpress.com.bd/editorial`, `site:dhakatribune.com/opinion` | RSS | 12/11/12/12/6 items, newest 9–11 Nov (verified 2026-11-11) | **Editorial** — one route per paper, tagged `editorial` |
| Daily Star sitemap index | sitemap | Index loads (200) but child sitemaps fail from this VM | Partial — not relied on |
| Financial Express sitemap | sitemap | `IncompleteRead` on every attempt from this VM | Flaky — not relied on |

**Dropped (verified, recorded in every freshness report):**

| Route | Evidence |
|---|---|
| TBS RSS | HTTP 200 but latest item 12 Nov 2021 |
| Daily Star RSS | HTTP 200 but latest item 1 Jun 2026 |
| Dhaka Tribune `/feed` | HTTP 404 |
| New Age | HTTP 403 (Cloudflare) |
| Daily Observer | Unreachable from this VM |
| BSS | HTTP 403 |
| Paper homepages | Bot-blocked / unreliable from this VM; not used |

## Two honest limits of the Google News route

1. Its article links are opaque Google redirect URLs. The token
   decodes to an opaque 145-byte blob (no publisher URL inside), and
   the redirect page is JavaScript with no article text in the static
   HTML — both verified 2026-11-07. So Google News items are kept
   with their Google News link (it opens the real article in a
   browser) and no body is fetched from them. Bodies come from the
   direct-URL routes (Bing, Prothom Alo).
2. Google News is a discovery feed, not a source of truth: every
   item still names its real publication (the `<source>` element),
   and the Summarise step works from title + source + description
   + any fetched body — nothing is invented.

## Resolving a Google-News-only story: `resolve.py` (added 2026-11-14)

A Google News redirect itself still cannot be resolved (limit 1
above — re-verified 2026-11-14). But the story's direct URL can
usually be found another way, so a kept or promoted-borderline
story need not be dropped under Rule 8. Run it on the handful of
stories that matter after ranking — not on all 227 Google items:

```
python3 tools/collector/resolve.py --title "<Google News headline>" \
    --source "<publication>" --date 2026-11-14
```

Exit 0 prints a verified direct URL; exit 1 means not resolved and
the story stays dropped. Routes, in order: (1) TBS sitemap
(`tbsnews.net/sitemap.xml` -> monthly child sitemaps, slug-token
match); (2) Bing News RSS with a short keyword query first, then the
full headline. Every candidate is verified by fetching the page
(HTTP 200, page title shares >=4 distinctive tokens with the
headline, body >=500 chars). Aggregators (msn.com, tradersunion,
etc.) are rejected — only known publisher domains are accepted.

Verified live 2026-11-14 (Edition 8's dropped stories): Islami Bank
Tk6,000cr -> TBS direct URL (sitemap); paraquat ban -> who.int
original (Bing keyword query). Known misses, honestly recorded:
Reuters LNG story (Bing surfaces only the MSN syndication, not the
Reuters original) and BSS stories (BSS is 403 from this VM and Bing
does not return them). A miss is a miss — never substitute an
aggregator URL or invent a slug.

## Paste is optional, never required

If `engine/paste/paste-YYYY-MM-DD.md` exists it is merged in
(`found_via: "paste"`). If it does not exist the run proceeds
normally. Nobody has to paste anything for a run to work — that was
the point of this tool (Rudro has no time to paste each morning).

## Wiring

`engine/run_daily.py` calls this tool instead of the old
`engine/collect.py` (kept in place, marked superseded — it is not
deleted, so old runs stay reproducible). The daily cron
(`nirjas-daily-engine`, 08:00 Asia/Dhaka) runs `run_daily.py`,
which stops at the human review gate. Nothing here auto-publishes.

## Free-only

Stdlib only. No API key, no paid service, no paid hosting needed to
run it. The AI brain stays Rudro's free Claude Project. the original app's
own API is never used.
