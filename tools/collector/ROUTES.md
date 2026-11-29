# Collector — verified routes (2026-11-07, evening Asia/Dhaka)

Verified live by the author with full date distributions. Re-verify
anytime: `python3 collect.py --check`. "Fresh" means the route's
newest item is within 2 days of the run.

## Working routes

### Bing News RSS — PRIMARY (direct publisher URLs)

Bing wraps each item link as `apiclick.aspx?...&url=<urlencoded
publisher URL>`; the Collector extracts the `url=` parameter, so
every Bing item carries a direct publisher URL and a real source
name (derived from the URL domain).

| Query | Items | Fresh (7 Nov 2026) |
|---|---|---|
| Bangladesh | 8–12 | 4× 7 Nov, 5× 6 Nov (first check); latest 05:55 UTC |
| Bangladesh economy | 12 | latest 6 Nov 22:03 UTC |
| Bangladesh politics | 11 | latest 5 Nov 16:00 UTC |
| Bangladesh bank | 7 | latest 6 Nov 23:01 UTC |
| Bangladesh education jobs | 6 | latest 3 Nov — **stale this check**; covered by Google News instead |
| site:thedailystar.net | 9 | latest 6 Nov 21:01 UTC |
| site:tbsnews.net | 12 | latest 6 Nov 23:43 UTC |
| site:dhakatribune.com | 12 | latest 6 Nov 23:38 UTC |
| site:thefinancialexpress.com.bd | 11 | latest 6 Nov 22:24 UTC |
| site:en.prothomalo.com | 9 | latest 7 Nov 07:41 UTC |

Bing RSS item counts vary run to run (8–12 per query); that is normal.

### Google News RSS — DISCOVERY (redirect links, no bodies)

| Query | Items | Dated 7 Nov 2026 | Latest (UTC) |
|---|---|---|---|
| Bangladesh | 100 | 79 | 15:59 |
| Bangladesh economy | 100 | 12 | 15:40 |
| Bangladesh politics | 85 | 6 | 15:18 |
| Bangladesh bank | 100 | 11 | 15:30 |
| Bangladesh education jobs | 33 | 3 | 09:22 |
| site:thedailystar.net | 100 | 11 | 12:13 |
| site:tbsnews.net | 100 | 15 | 15:20 |
| site:dhakatribune.com | 100 | 42 | 15:07 |
| site:thefinancialexpress.com.bd | 100 | 3 | 08:20 |

Limits, all verified: the article token decodes to an opaque 145-byte
blob (no publisher URL inside); the redirect page is JavaScript with
no article text in the static HTML; a truncated token returns HTTP
400. So Google News items keep their Google News link (it opens the
real article in a browser) and no body is fetched from them.

### Prothom Alo English /feed — PRIMARY

HTTP 200, 10 items, **all dated 7 Nov 2026**, latest 15:41 UTC.
Direct URLs, bodies fetchable. (Feed redirects to `/stories.rss`.)

## Editorial routes (added 2026-11-11 — audit Fix 2)

One route per paper, all via **Bing News RSS with an unquoted
path-qualified `site:` query** (verified live 2026-11-11 by
test-fetching every route from this VM; quoted `"site:..."` queries
return 0 items — never quote). Items are tagged
`section="editorial"`, `found_via="editorial"` so the ranker can
detect them by tag as well as by URL path.

| Paper | Query | Items | Newest | Notes |
|---|---|---|---|---|
| Daily Star | `site:thedailystar.net/opinion` | 12 | 11 Nov | All `/opinion/` URLs |
| Prothom Alo EN | `site:en.prothomalo.com/opinion` | 11 | 10 Nov | Includes the 9 Nov AI-finance op-ed the audit found dropped |
| TBS | `site:tbsnews.net/thoughts` | 12 | 9 Nov | Opinion lives at `/thoughts`, NOT `/opinion` (dead legacy path, 2020 items — trap) |
| Financial Express | `site:thefinancialexpress.com.bd/editorial` | 12 | 10 Nov | URLs on e-paper host `today.thefinancialexpress.com.bd` (mirror; dedupes by title+source) |
| Dhaka Tribune | `site:dhakatribune.com/opinion` | 6 | 10 Nov | ONLY working DT route — section page + all sitemaps are 403 Cloudflare from this VM |

Expected: **~15–20 opinion items/day gross, ~12–16 unique fresh
items/day after dedupe** (target was 8–12; was 2–4 before). A stale
straggler or two slips in (one DS item from May 2021) — the 2-day
freshness cutoff drops them.

### Supplements verified but not wired (Bing already exceeds the target)

| Route | Evidence |
|---|---|
| Daily Star 2026 sitemap (`thedailystar.net/sitemaps/2026/sitemap-2026-1.xml`) | curl: 8.68 MB, 48,797 URLs, 1,802 `/opinion/`; 7 on 11 Nov, 6 on 10 Nov, 7 on 9 Nov. urllib fails (`IncompleteRead` after 3.29 MB) — curl + streaming grep only, never load whole file into memory. |
| Prothom Alo news sitemap (`en.prothomalo.com/news_sitemap.xml`) | urllib 200, 92 KB, 80 items (rolling ~48 h), 7 opinion with `<news:title>` + `<news:publication_date>`. |
| FE category page (`thefinancialexpress.com.bd/category/editorial`) | curl 200, 10 `/editorial/` links; urllib fails (`IncompleteRead`). Date trap: first slot is a PINNED old editorial (2026-07-24) — take the date from the article page's JSON-LD `datePublished`, never from list position. |
| FE sitemap | curl works today but is categories-only (zero article URLs). Useless for articles. |

## Partial / flaky — not relied on

| Route | Evidence |
|---|---|
| Daily Star sitemap index | Index loads (HTTP 200, 6,332 bytes, child `sitemaps/2026/sitemap-2026-1.xml` listed) but child sitemap fetches fail from this VM (empty response). Daily Star is covered by Bing `site:` + Google News `site:` instead. |
| Financial Express sitemap | `IncompleteRead (0 bytes read)` on every attempt from this VM (3 tries). An earlier engine run got 79 URLs from it, so it is flaky, not dead — but not a primary route. FE is covered by Bing `site:` + Google News `site:` instead. |

## Dropped — verified stale or blocked

| Route | Evidence |
|---|---|
| TBS RSS (`tbsnews.net/rss.xml`) | HTTP 200, 10 items, latest 12 Nov 2021 |
| Daily Star RSS (`thedailystar.net/rss.xml`) | Connection fails from this VM; previously verified latest item 1 Jun 2026 |
| Dhaka Tribune `/feed` | HTTP 404 |
| New Age homepage | HTTP 403 (Cloudflare) |
| The Daily Observer | Unreachable from this VM |
| BSS homepage | HTTP 403 |
| Paper homepages generally | Bot-blocked / unreliable from this VM; not used |

## End-to-end proof (2026-11-07)

- `collect.py --check --date 2026-11-08`: **19 fresh routes**, 320 unique
  articles in the 2-day window (576 stale items dropped, mostly old
  Google News results).
- `collect.py --date 2026-11-07` with **no paste file at all**: **407
  unique articles** (62 Bing, 341 Google News, 4 Prothom Alo direct).
  Paste is proven unnecessary.
- `collect.py --date 2026-11-08 --bodies`: 319–320 unique articles;
  bodies fetched for **36 of 69 direct URLs (52%)** — the rest fail
  with 403 / connection resets from bot-protected sites (Daily Star
  et al.). The Summarise step works from title + source +
  description + body where available; nothing is invented.
- Top sources in the 8 Nov run (after source-name fixes): Dhaka
  Tribune 68, The Business Standard 61, The Daily Star 56, The
  Financial Express 24, Prothom Alo English 22, BSS 17, New Age 8.
