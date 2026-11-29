#!/usr/bin/env python3
"""Nirjas Collector — one job only: collect today's news,
automatically, free, with no manual paste needed.

Why this name: it is the project's collector, and nothing else. It has
one job (collect), one output (articles-YYYY-MM-DD.json in the engine's
format), and no other responsibilities. It is a standalone tool: it
does not import anything from the engine, so it can be run, tested and
deployed on its own.

Usage:
  python3 collect.py --date YYYY-MM-DD [--bodies] [--out DIR]
  python3 collect.py --check [--date YYYY-MM-DD]   # freshness report only
  python3 collect.py --sources                    # list routes + status

Routes — verified live on 2026-11-07 (evening, Asia/Dhaka); see
ROUTES.md / README.md for the full table with dates. Only routes
proven fresh are used; anything stale or blocked is dropped and
recorded, never silently retried as if it worked:
  * Bing News RSS (PRIMARY — gives DIRECT publisher URLs, extracted
    from the url= parameter of each item link). Queries cover
    Bangladesh, economy, politics, bank, education/jobs, and
    site: searches for Daily Star, TBS, Dhaka Tribune, Financial
    Express and Prothom Alo.
  * Google News RSS (DISCOVERY — very fresh: 79 items dated 7 Nov
    2026 for "Bangladesh" alone; but its article links are opaque
    Google redirect URLs that cannot be resolved to publisher URLs
    with stdlib HTTP — the redirect page is JavaScript, the token
    decodes to an opaque blob, and no article text is in the static
    HTML (all verified tonight). Items are kept with their Google
    News link, which opens the real article in a browser; no body
    is fetched from them and no body text is invented.
  * Prothom Alo English /feed (direct URLs, all 10 items dated
    7 Nov 2026; bodies fetchable).
  * Editorial Bing News RSS (added 2026-11-11, audit Fix 2):
    path-qualified site: queries for the opinion/editorial sections
    of all five papers (Daily Star /opinion, Prothom Alo /opinion,
    TBS /thoughts, Financial Express /editorial, Dhaka Tribune
    /opinion), tagged section='editorial', found_via='editorial'.
    Verified live 2026-11-11: 12/11/12/12/6 items, newest 9-11 Nov;
    expected ~12-16 unique fresh opinion items/day (was 2-4).
DROPPED (verified stale/blocked, recorded in the freshness report):
  TBS RSS (latest item 12 Nov 2021), Daily Star RSS (latest 1 Jun
  2026), Dhaka Tribune /feed (404), New Age (403), Daily Observer
  (unreachable), BSS (403), Financial Express sitemap (IncompleteRead
  from this VM — flaky, not a primary route), Daily Star sitemap index
  (index loads but child sitemaps fail from this VM — partial only).
  Homepages are bot-blocked/unreliable from this VM and are not used.
  the original app's own API is never used.

Paste is OPTIONAL only: if engine/paste/paste-YYYY-MM-DD.md exists it
is merged in (found_via "paste"); if it does not exist the run
proceeds normally. Nobody has to paste anything for a run to work.

Output (same shape as the old engine collect.py, so clean_rank.py and
the rest of the pipeline work unchanged):
  <out>/articles-YYYY-MM-DD.json   {"date", "collected", "articles": [...]}
  <out>/freshness-YYYY-MM-DD.json  {"date", "sources", "paste_file_found",
                                    "paste_count", "dropped_stale"}
Each article: {"title", "url", "source", "section", "published",
"summary", "found_via"} plus "body_text"/"body_error" with --bodies
(bodies are fetched for direct URLs only).

Stdlib only. No API key, no paid service, no competitor API.
"""
import argparse
import html as _html
import re
import ssl
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

VERSION = "1.0.0"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "Nirjas-Collector/1.0 (free daily news collector)"}
ROOT = Path(__file__).resolve().parent.parent.parent  # ~/workspace/nirjas/
ENGINE = ROOT / "engine"

BING_QUERIES = [
    "Bangladesh",
    "Bangladesh economy",
    "Bangladesh politics",
    "Bangladesh bank",
    "Bangladesh education jobs",
    "site:thedailystar.net",
    "site:tbsnews.net",
    "site:dhakatribune.com",
    "site:thefinancialexpress.com.bd",
    "site:en.prothomalo.com",
]
# Editorial routes (audit Fix 2, 2026-11-11; verified live 2026-11-11
# by test-fetching every route). Bing News RSS with an UNQUOTED
# path-qualified site: query returns only on-path items, with title +
# direct publisher URL (unwrapped from apiclick) + pubDate, via the
# collector's own urllib fetch. Quoted "site:..." queries return 0
# items — never quote. TBS opinion lives at /thoughts, NOT /opinion
# (the /opinion path is a dead legacy page returning 2020 items).
# FE results come from the e-paper host today.thefinancialexpress.com.bd
# (mirror of the same editorials; dedupe by title+source collapses
# them with main-site items). DT has NO working direct route from this
# VM (403 Cloudflare on section page and all sitemaps) — Bing is its
# only route. Target: 8-12 opinion items/day (was 2-4). Supplements
# verified but not wired (Bing already exceeds the target; see
# ROUTES.md): DS 2026 sitemap via curl (6-7 opinion/day), PA
# news_sitemap.xml via urllib, FE category/editorial via curl (date
# from article JSON-LD; first slot is a pinned Jul-2026 piece).
EDITORIAL_BING_QUERIES = [
    "site:thedailystar.net/opinion",
    "site:en.prothomalo.com/opinion",
    "site:tbsnews.net/thoughts",
    "site:thefinancialexpress.com.bd/editorial",
    "site:dhakatribune.com/opinion",
]
GN_QUERIES = [
    "Bangladesh",
    "Bangladesh economy",
    "Bangladesh politics",
    "Bangladesh bank",
    "Bangladesh education jobs",
    "site:thedailystar.net",
    "site:tbsnews.net",
    "site:dhakatribune.com",
    "site:thefinancialexpress.com.bd",
]
PROTHOM_ALO_FEED = "https://en.prothomalo.com/feed"

# Routes proven stale/blocked on 2026-11-07 — listed so --sources can
# show them as dropped, with the evidence, instead of hiding them.
DROPPED = [
    ("The Daily Star RSS", "https://www.thedailystar.net/rss.xml",
     "HTTP 200 but latest item 1 Jun 2026 (stale)"),
    ("TBS RSS", "https://www.tbsnews.net/rss.xml",
     "HTTP 200 but latest item 12 Nov 2021 (stale)"),
    ("Dhaka Tribune /feed", "https://www.dhakatribune.com/feed",
     "HTTP 404"),
    ("New Age", "https://www.newagebd.net/",
     "HTTP 403 (Cloudflare)"),
    ("The Daily Observer", "https://www.observerbd.com/",
     "unreachable from this VM"),
    ("BSS", "https://www.bssnews.net/",
     "HTTP 403"),
    ("Financial Express sitemap", "https://thefinancialexpress.com.bd/sitemap.xml",
     "IncompleteRead on every attempt from this VM (flaky, not relied on)"),
    ("Daily Star sitemap index", "https://www.thedailystar.net/sitemap.xml",
     "index loads (HTTP 200) but child sitemaps fail from this VM (partial)"),
]

SKIP_URL_PARTS = ["/sports/", "/sports", "/entertainment/", "/lifestyle/",
                  "/fashion/", "/opinion/cartoon"]

# Bing News RSS items carry no <source> element — the publication is
# only in the direct URL. Derive it from the domain so every article
# still names its real source (never "Bing News" as the source).
DOMAIN_SOURCES = {
    "thedailystar.net": "The Daily Star",
    "tbsnews.net": "The Business Standard",
    "dhakatribune.com": "Dhaka Tribune",
    "thefinancialexpress.com.bd": "The Financial Express",
    "en.prothomalo.com": "Prothom Alo English",
    "prothomalo.com": "Prothom Alo English",
    "apnews.com": "AP News",
    "bssnews.net": "BSS",
    "daily-sun.com": "Daily Sun",
    "newagebd.net": "New Age",
    "observerbd.com": "The Daily Observer",
    "nytimes.com": "The New York Times",
    "bbc.com": "BBC",
    "reuters.com": "Reuters",
    "aljazeera.com": "Al Jazeera",
}


def source_from_url(url):
    try:
        host = urllib.parse.urlparse(url).netloc.lower()
    except Exception:
        return ""
    host = host[4:] if host.startswith("www.") else host
    if host in DOMAIN_SOURCES:
        return DOMAIN_SOURCES[host]
    for dom, name in DOMAIN_SOURCES.items():
        if host.endswith("." + dom):
            return name
    if host.endswith(".msn.com") or host == "msn.com":
        return "MSN"
    return host.replace("-", " ").title() if host else ""


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_text(url, timeout=25):
    return fetch(url, timeout).decode("utf-8", "ignore")


def clean_html(text):
    text = re.sub(r"<script.*?</script>|<style.*?</style>|<noscript.*?</noscript>",
                  " ", text or "", flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return _html.unescape(re.sub(r"\s+", " ", text)).strip()


def parse_pubdate(raw):
    if not raw:
        return None
    raw = raw.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        raw += "T12:00:00+00:00"
    try:
        dt = parsedate_to_datetime(raw)
        if dt is not None:
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _grab(block, tag):
    m = re.search(rf"<{tag}>(.*?)</{tag}>", block, re.S)
    if not m:
        return ""
    v = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", m.group(1), flags=re.S)
    return _html.unescape(re.sub(r"<[^>]+>", "", v)).strip()


def _direct_url(link):
    """Bing News RSS wraps the publisher URL in an apiclick link:
    .../apiclick.aspx?...&url=<urlencoded publisher URL>&... — extract it.
    Returns the direct URL, or the original link if there is none."""
    try:
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
        if "url" in qs and qs["url"]:
            return qs["url"][0]
    except Exception:
        pass
    return link


def _is_direct(url):
    return "news.google.com" not in url and "bing.com/news/apiclick" not in url


def parse_rss_items(text, default_source, found_via, section=""):
    items = []
    for block in re.findall(r"<item>(.*?)</item>", text, re.S):
        title = _grab(block, "title")
        link = _grab(block, "link")
        if not title or not link:
            continue
        if found_via in ("bing", "editorial"):
            link = _direct_url(link)
        source = _grab(block, "source") or default_source
        if not _grab(block, "source"):
            # <source url="...">Name</source> carries attributes, so the
            # plain-tag grab above misses it — match it explicitly.
            m = re.search(r"<source[^>]*>([^<]+)</source>", block)
            if m:
                source = _html.unescape(m.group(1)).strip()
        # Bing News RSS items carry no <source> element: derive the
        # publication from the direct URL's domain instead.
        if found_via in ("bing", "editorial") and (not source or source == default_source):
            source = source_from_url(link) or default_source
        # <source url="...">Name</source> — _grab already strips tags.
        desc = clean_html(_grab(block, "description"))[:600]
        pub = _grab(block, "pubDate") or _grab(block, "dc:date")
        if any(p in link for p in SKIP_URL_PARTS):
            continue
        items.append({"title": title, "url": link, "source": source,
                      "section": section, "published": pub, "summary": desc,
                      "found_via": found_via})
    return items


def collect_bing(report):
    all_items, fresh = [], False
    for q in BING_QUERIES:
        url = ("https://www.bing.com/news/search?q="
               + urllib.parse.quote(q) + "&format=rss")
        name = f"Bing News: {q}"
        try:
            text = fetch_text(url)
        except Exception as e:
            report[name] = {"method": "bing-rss", "status": f"fetch failed: {e}",
                            "items": 0, "fresh": False}
            continue
        items = parse_rss_items(text, "Bing News", "bing")
        dates = [parse_pubdate(i["published"]) for i in items]
        dates = [d for d in dates if d]
        latest = max(dates).isoformat() if dates else None
        is_fresh = bool(dates) and (datetime.now(timezone.utc) - max(dates)).days <= 2
        fresh = fresh or is_fresh
        report[name] = {"method": "bing-rss", "status": f"HTTP 200, {len(items)} items",
                        "latest_item": latest, "items": len(items), "fresh": is_fresh}
        all_items.extend(items)
    return all_items, fresh


def collect_editorial_bing(report):
    """Editorial/opinion routes (audit Fix 2). Same Bing RSS machinery
    as collect_bing, but with path-qualified site: queries and the
    items tagged section='editorial', found_via='editorial' so the
    ranker can detect them by tag as well as by URL path. Verified
    live 2026-11-11: 12/11/12/12/6 items per query, newest 9-11 Nov.
    A stale straggler or two slips in (one DS item from May 2021) —
    the 2-day freshness cutoff in collect() drops them, as it does
    for every route."""
    all_items, fresh = [], False
    for q in EDITORIAL_BING_QUERIES:
        url = ("https://www.bing.com/news/search?q="
               + urllib.parse.quote(q) + "&format=rss")
        name = f"Editorial Bing: {q}"
        try:
            text = fetch_text(url)
        except Exception as e:
            report[name] = {"method": "bing-rss-editorial",
                            "status": f"fetch failed: {e}",
                            "items": 0, "fresh": False}
            continue
        items = parse_rss_items(text, "Bing News", "editorial",
                                section="editorial")
        dates = [parse_pubdate(i["published"]) for i in items]
        dates = [d for d in dates if d]
        latest = max(dates).isoformat() if dates else None
        is_fresh = bool(dates) and (datetime.now(timezone.utc) - max(dates)).days <= 2
        fresh = fresh or is_fresh
        report[name] = {"method": "bing-rss-editorial",
                        "status": f"HTTP 200, {len(items)} items",
                        "latest_item": latest, "items": len(items), "fresh": is_fresh}
        all_items.extend(items)
    return all_items, fresh


def collect_googlenews(report):
    all_items, fresh = [], False
    for q in GN_QUERIES:
        url = ("https://news.google.com/rss/search?q="
               + urllib.parse.quote(q) + "&hl=en-GB&gl=BD&ceid=BD:en")
        name = f"Google News: {q}"
        try:
            text = fetch_text(url)
        except Exception as e:
            report[name] = {"method": "google-news-rss", "status": f"fetch failed: {e}",
                            "items": 0, "fresh": False}
            continue
        items = parse_rss_items(text, "Google News", "google-news")
        dates = [parse_pubdate(i["published"]) for i in items]
        dates = [d for d in dates if d]
        latest = max(dates).isoformat() if dates else None
        is_fresh = bool(dates) and (datetime.now(timezone.utc) - max(dates)).days <= 2
        fresh = fresh or is_fresh
        report[name] = {"method": "google-news-rss", "status": f"HTTP 200, {len(items)} items",
                        "latest_item": latest, "items": len(items), "fresh": is_fresh}
        all_items.extend(items)
    return all_items, fresh


def collect_prothomalo(report):
    name = "Prothom Alo English"
    try:
        text = fetch_text(PROTHOM_ALO_FEED)
    except Exception as e:
        report[name] = {"method": "rss", "status": f"fetch failed: {e}",
                        "items": 0, "fresh": False}
        return [], False
    items = parse_rss_items(text, name, "rss")
    dates = [parse_pubdate(i["published"]) for i in items]
    dates = [d for d in dates if d]
    latest = max(dates).isoformat() if dates else None
    fresh = bool(dates) and (datetime.now(timezone.utc) - max(dates)).days <= 2
    report[name] = {"method": "rss", "status": f"HTTP 200, {len(items)} items",
                    "latest_item": latest, "items": len(items), "fresh": fresh}
    return items, fresh


def read_paste_file(day):
    """Optional extra only. Returns (articles, found)."""
    path = ENGINE / "paste" / f"paste-{day}.md"
    if not path.exists():
        return [], False
    text = path.read_text(encoding="utf-8")
    articles = []
    for b in re.split(r"^##\s+", text, flags=re.M)[1:]:
        lines = b.strip().splitlines()
        if not lines:
            continue
        title, url, source, pub, note = lines[0].strip(), "", "", "", ""
        for ln in lines[1:]:
            m = re.match(r"-\s*URL:\s*(\S+)", ln)
            if m:
                url = m.group(1).strip()
            m = re.match(r"-\s*Source:\s*(.+)", ln)
            if m:
                source = m.group(1).strip()
            m = re.match(r"-\s*Published:\s*(.+)", ln)
            if m:
                pub = m.group(1).strip()
            m = re.match(r"-\s*Note:\s*(.+)", ln)
            if m:
                note = m.group(1).strip()
        if url and title:
            articles.append({"title": title, "url": url,
                             "source": source or "Pasted by operator",
                             "section": "", "published": pub,
                             "summary": note, "found_via": "paste"})
    return articles, True


def fetch_bodies(articles):
    n = ok = 0
    for a in articles:
        if not _is_direct(a["url"]):
            a["body_text"] = ""
            a["body_error"] = "no direct URL (Google News redirect); body not fetched"
            continue
        n += 1
        try:
            body = clean_html(fetch_text(a["url"]))
            i = body.find(a["title"][:40])
            a["body_text"] = body[i:i + 4000] if i >= 0 else body[:4000]
            ok += 1
        except Exception as e:
            a["body_text"] = ""
            a["body_error"] = str(e)
    return ok, n


def dedupe(items):
    """De-duplicate by URL, then by (normalised title, source), keeping
    a direct publisher URL over a Google News redirect for the same story."""
    by_url, seen_urls = {}, set()
    for a in items:
        if a["url"] not in seen_urls:
            seen_urls.add(a["url"])
            by_url[a["url"]] = a
    out, seen_keys = [], {}
    for a in by_url.values():
        key = (re.sub(r"[^a-z0-9]+", " ", a["title"].lower()).strip(),
               a["source"].lower().strip())
        prev = seen_keys.get(key)
        if prev is None:
            seen_keys[key] = a
            out.append(a)
        elif _is_direct(a["url"]) and not _is_direct(prev["url"]):
            out[out.index(prev)] = a
            seen_keys[key] = a
    return out


def collect(day, bodies=False):
    report, all_items = {}, []
    for fn in (collect_bing, collect_googlenews, collect_prothomalo,
               collect_editorial_bing):
        got, _ = fn(report)
        all_items.extend(got)
    for name, url, why in DROPPED:
        report[f"DROPPED: {name}"] = {"method": "dropped", "status": why,
                                      "items": 0, "fresh": False}
    pasted, found = read_paste_file(day)
    all_items.extend(pasted)
    uniq = dedupe(all_items)
    cutoff = (datetime.fromisoformat(day) - timedelta(days=2)).replace(
        tzinfo=timezone.utc)
    kept, dropped_stale = [], 0
    for a in uniq:
        pub = parse_pubdate(a.get("published") or "")
        if pub and pub < cutoff:
            dropped_stale += 1
            continue
        kept.append(a)
    body_ok = body_tried = 0
    if bodies:
        body_ok, body_tried = fetch_bodies(kept)
    return kept, report, {"paste_found": found, "paste_count": len(pasted),
                          "dropped_stale": dropped_stale,
                          "body_ok": body_ok, "body_tried": body_tried}


def print_report(report):
    fresh_n = sum(1 for r in report.values()
                  if r.get("fresh") and not r.get("method") == "dropped")
    print(f"[collector] fresh routes: {fresh_n}")
    for name, r in report.items():
        flag = "FRESH" if r.get("fresh") else ("dropped" if r.get("method") == "dropped" else "stale/failed")
        print(f"  [{flag}] {name}: {r['status']}"
              + (f" | latest {r['latest_item']}" if r.get("latest_item") else ""))


def main():
    ap = argparse.ArgumentParser(prog="collect",
                                 description="Nirjas Collector v" + VERSION)
    ap.add_argument("--date", default=datetime.now(timezone.utc).date().isoformat(),
                    help="edition date YYYY-MM-DD (default: today UTC)")
    ap.add_argument("--bodies", action="store_true",
                    help="also fetch article body text (direct URLs only)")
    ap.add_argument("--out", default=None,
                    help="output dir (default: engine/runs/<date>)")
    ap.add_argument("--check", action="store_true",
                    help="freshness report only; write no files")
    ap.add_argument("--sources", action="store_true",
                    help="list collection routes and their verified status")
    args = ap.parse_args()
    if args.sources:
        print(f"Nirjas Collector v{VERSION} — routes (verified 2026-11-07):")
        print("  Bing News RSS (primary, direct URLs):")
        for q in BING_QUERIES:
            print(f"    - {q}")
        print("  Google News RSS (discovery, redirect links):")
        for q in GN_QUERIES:
            print(f"    - {q}")
        print(f"  Prothom Alo English /feed: {PROTHOM_ALO_FEED}")
        print("  Editorial Bing RSS (path-qualified site: queries, "
              "tag editorial):")
        for q in EDITORIAL_BING_QUERIES:
            print(f"    - {q}")
        print("  Dropped (verified stale/blocked):")
        for name, url, why in DROPPED:
            print(f"    - {name}: {why}")
        print("  Paste file: optional only (engine/paste/paste-YYYY-MM-DD.md)")
        return 0
    day = args.date
    kept, report, meta = collect(day, bodies=args.bodies)
    print_report(report)
    print(f"[collector] paste file: {'found, ' + str(meta['paste_count']) + ' articles' if meta['paste_found'] else 'none (optional, not required)'}")
    print(f"[collector] dropped stale: {meta['dropped_stale']}")
    if args.bodies:
        print(f"[collector] bodies fetched: {meta['body_ok']}/{meta['body_tried']} direct URLs")
    if args.check:
        fresh_n = sum(1 for r in report.values()
                      if r.get("fresh") and r.get("method") != "dropped")
        print(f"[collector] CHECK: {fresh_n} fresh routes, {len(kept)} unique "
              f"articles in window (no files written)")
        return 0 if fresh_n and kept else 1
    outdir = Path(args.out) if args.out else ENGINE / "runs" / day
    outdir.mkdir(parents=True, exist_ok=True)
    import json
    (outdir / f"articles-{day}.json").write_text(
        json.dumps({"date": day, "collected": len(kept), "articles": kept},
                   indent=2, ensure_ascii=False), encoding="utf-8")
    (outdir / f"freshness-{day}.json").write_text(
        json.dumps({"date": day, "sources": report,
                    "paste_file_found": meta["paste_found"],
                    "paste_count": meta["paste_count"],
                    "dropped_stale": meta["dropped_stale"]},
                   indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[collector] {day}: {len(kept)} unique articles. "
          f"Wrote {outdir}/articles-{day}.json")
    return 0 if kept else 1


if __name__ == "__main__":
    raise SystemExit(main())
