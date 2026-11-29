#!/usr/bin/env python3
"""Backfill collector for Nirjas editions 2026-11-01..06.

Date-restricted routes (all verified live 2026-11-08 from this VM):
  * Daily Star 2026 sitemap (one file, <lastmod> per article) — direct URLs.
  * Prothom Alo English daily sitemaps sitemap-daily-YYYY-MM-DD.xml — direct URLs.
  * Bing News RSS with date terms ("November 1 2026") — direct publisher
    URLs via the apiclick url= parameter; items kept only when pubDate
    (converted to Asia/Dhaka) falls on the target date.
  * Google News RSS with after:/before: windows — DISCOVERY ONLY
    (redirect links, no direct URL); saved separately, never used as a
    story source.
Dropped for backfill: TBS archive (URL ignores the date, returns latest),
FE archive (Next.js, no article links in static HTML), Dhaka Tribune
(403 from this VM), New Age (403), BSS (connection closed).
Bodies are fetched for direct URLs only and an article is kept only
when its verified published date (datePublished / article:published_time,
converted to Asia/Dhaka) is the target date. Nothing is invented.
Output per day: engine/runs/<date>/articles-<date>.json (collector format)
+ freshness-<date>.json + discovery-<date>.json (Google News only).
Usage: python3 collect_backfill.py [--date YYYY-MM-DD] [--bodies]
"""
import argparse, html, json, re, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
      "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
      "Accept-Language": "en-GB,en;q=0.9"}
ROOT = Path(__file__).resolve().parent.parent.parent
RUNS = ROOT / "engine" / "runs"
DH = timezone(timedelta(hours=6))
DS_SITEMAP = Path("/tmp/ds2026.xml")

BING_QUERIES = ["Bangladesh", "Bangladesh economy", "Bangladesh politics",
                "Bangladesh bank", "Bangladesh education jobs",
                "site:thedailystar.net", "site:tbsnews.net", "site:dhakatribune.com",
                "site:thefinancialexpress.com.bd", "site:en.prothomalo.com",
                "site:bssnews.net"]
GN_QUERIES = ["Bangladesh", "Bangladesh economy", "Bangladesh politics",
              "Bangladesh bank", "Bangladesh education jobs",
              "site:thedailystar.net", "site:tbsnews.net", "site:dhakatribune.com",
              "site:thefinancialexpress.com.bd", "site:en.prothomalo.com"]
SKIP_PATHS = ("/sports/", "/entertainment/")

def fetch(url, timeout=25):
    import time as _t
    last = None
    for attempt in range(3):
        req = urllib.request.Request(url, headers=UA)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            last = e
            partial = getattr(e, "partial", b"")
            if partial:
                return partial
            _t.sleep(4 * (attempt + 1))
    raise last

def fetch_text(url, timeout=25):
    return fetch(url, timeout).decode("utf-8", "ignore")

def dhaka_date(dt):
    return dt.astimezone(DH).date().isoformat() if dt else None

def parse_dt(raw):
    if not raw:
        return None
    raw = raw.strip()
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

def domain_source(url):
    m = re.search(r"https?://(?:www\.)?([^/]+)", url or "")
    host = (m.group(1) if m else "unknown").lower()
    names = {"thedailystar.net": "The Daily Star", "tbsnews.net": "The Business Standard",
             "en.prothomalo.com": "Prothom Alo English", "prothomalo.com": "Prothom Alo",
             "dhakatribune.com": "Dhaka Tribune", "thefinancialexpress.com.bd": "The Financial Express",
             "newagebd.net": "New Age", "bssnews.net": "BSS", "observerbd.com": "The Daily Observer",
             "daily-sun.com": "Daily Sun", "risingbd.com": "RisingBD", "unb.com.bd": "UNB",
             "bdnews24.com": "bdnews24.com", "jagonews24.com": "Jagonews24"}
    for k, v in names.items():
        if host == k or host.endswith("." + k):
            return v
    return host

def ds_urls_for(day):
    out = []
    data = DS_SITEMAP.read_text(encoding="utf-8", errors="ignore")
    for loc, lm in re.findall(r"<loc>(https://www\.thedailystar\.net/[^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>", data):
        if lm.startswith(day) and not any(p in loc for p in SKIP_PATHS):
            out.append(loc)
    return sorted(set(out))

def pa_urls_for(day):
    try:
        xml = fetch_text(f"https://en.prothomalo.com/sitemap/sitemap-daily-{day}.xml")
    except Exception as e:
        print(f"  PA sitemap {day}: ERROR {e}", flush=True)
        return []
    urls = re.findall(r"<loc>(https://en\.prothomalo\.com/[^<]+)</loc>", xml)
    return sorted(set(u for u in urls if not any(p in u for p in SKIP_PATHS)))

def bing_for(day, dayname):
    out = []
    for q in BING_QUERIES:
        query = f"{q} November {dayname} 2026"
        url = "https://www.bing.com/news/search?q=" + urllib.parse.quote(query) + "&format=rss"
        try:
            xml = fetch_text(url)
        except Exception as e:
            print(f"  Bing {q!r}: ERROR {e}", flush=True); continue
        for it in re.findall(r"<item>(.*?)</item>", xml, re.S):
            t = re.search(r"<title>(.*?)</title>", it, re.S)
            d = re.search(r"<pubDate>(.*?)</pubDate>", it, re.S)
            l = re.search(r"<link>(.*?)</link>", it, re.S)
            if not (t and d and l):
                continue
            dt = parse_dt(html.unescape(d.group(1)))
            if dhaka_date(dt) != day:
                continue
            link = html.unescape(l.group(1))
            m = re.search(r"[?&]url=([^&]+)", link)
            if not m:
                continue
            direct = urllib.parse.unquote(m.group(1))
            title = html.unescape(re.sub(r"<[^>]+>", "", t.group(1))).strip()
            out.append({"title": title, "url": direct, "source": domain_source(direct),
                        "published": dt.astimezone(DH).isoformat(), "found_via": f"bing:{q}"})
    return out

def google_discovery(day, nxt):
    out = []
    for q in GN_QUERIES:
        qq = f"{q} after:{day} before:{nxt}"
        url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(qq) +
               "&hl=en-GB&gl=GB&ceid=GB:en")
        try:
            xml = fetch_text(url)
        except Exception as e:
            print(f"  GoogleNews {q!r}: ERROR {e}", flush=True); continue
        for it in re.findall(r"<item>(.*?)</item>", xml, re.S):
            t = re.search(r"<title>(.*?)</title>", it, re.S)
            d = re.search(r"<pubDate>(.*?)</pubDate>", it, re.S)
            s = re.search(r"<source[^>]*>(.*?)</source>", it, re.S)
            l = re.search(r"<link>(.*?)</link>", it, re.S)
            if not (t and d):
                continue
            dt = parse_dt(html.unescape(d.group(1)))
            if dhaka_date(dt) != day:
                continue
            title = html.unescape(re.sub(r"<[^>]+>", "", t.group(1))).strip()
            # strip trailing " - Outlet"
            title = re.sub(r"\s+[-|]\s+[^-|]{1,50}$", "", title)
            out.append({"title": title,
                        "source": html.unescape(s.group(1)).strip() if s else "",
                        "published": dt.astimezone(DH).isoformat(),
                        "google_news_url": html.unescape(l.group(1)).strip() if l else "",
                        "found_via": f"googlenews:{q}"})
    seen, uniq = set(), []
    for a in out:
        k = a["title"].lower()
        if k not in seen:
            seen.add(k); uniq.append(a)
    return uniq

def clean_html(text):
    text = re.sub(r"<script.*?</script>|<style.*?</style>|<noscript.*?</noscript>", " ", text or "", flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return html.unescape(re.sub(r"\s+", " ", text)).strip()

def fetch_html_curl(url, timeout=30):
    """Article pages via curl: urllib gets truncated DS pages (72KB vs
    curl's full 115KB) because the connection is cut mid-body."""
    import subprocess
    r = subprocess.run(["curl", "-sL", "--max-time", str(timeout),
                        "-A", UA["User-Agent"], url],
                       capture_output=True, timeout=timeout + 10)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError(f"curl rc={r.returncode} stderr={r.stderr[:200]!r}")
    return r.stdout.decode("utf-8", "ignore")


def extract_article(url):
    """Fetch one article page; return dict or {'url':..,'body_error':..}."""
    try:
        raw = fetch_html_curl(url)
    except Exception as e:
        return {"url": url, "body_error": f"fetch failed: {e}"}
    title = None
    m = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', raw)
    if not m:
        m = re.search(r"<title>(.*?)</title>", raw, re.S)
        title = html.unescape(clean_html(m.group(1))).strip() if m else ""
        title = re.sub(r"\s*\|\s*(The Daily Star|Prothom Alo|The Business Standard|Dhaka Tribune|The Financial Express).*$", "", title)
    else:
        title = html.unescape(m.group(1)).strip()
    pub = None
    m = re.search(r'"datePublished"\s*:\s*"([^"]+)"', raw)
    if not m:
        m = re.search(r'<meta[^>]+property="article:published_time"[^>]+content="([^"]+)"', raw)
    if not m:
        m = re.search(r'<meta[^>]+name="publish-date"[^>]+content="([^"]+)"', raw)
    if m:
        pub = parse_dt(m.group(1))
    if not pub:
        # Daily Star style: "Published : 1 November 2026" (often no time)
        # or "Updated : 1 November 2026, 11:16". Prefer Published.
        for label in ("Published", "Updated"):
            m = re.search(label + r"\s*:\s*(\d{1,2} \w+ 2026(?:, \d{1,2}:\d{2})?)", raw)
            if m:
                txt = m.group(1)
                try:
                    fmt = "%d %B %Y, %H:%M" if "," in txt else "%d %B %Y"
                    pub = datetime.strptime(txt, fmt).replace(tzinfo=DH)
                    if "," not in txt:
                        pub = pub.replace(hour=12)
                except Exception:
                    pub = None
                if pub:
                    break
    body = ""
    m = re.search(r'"articleBody"\s*:\s*"((?:[^"\\]|\\.)*)"', raw)
    if m:
        try:
            body = clean_html(json.loads('"' + m.group(1) + '"'))
        except Exception:
            body = ""
    if not body:
        art = re.search(r"<article[^>]*>(.*?)</article>", raw, re.S)
        scope = art.group(1) if art else raw
        paras = [clean_html(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", scope, re.S)]
        paras = [p for p in paras
                 if len(p) > 40 and "cookie" not in p.lower()[:30]
                 and "addEventListener" not in p and "querySelector" not in p
                 and "function(" not in p]
        body = " ".join(paras)
    body = re.sub(r"<[^>]+>", " ", body)
    body = re.sub(r"\s+", " ", body).strip()
    desc = ""
    m = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]+)"', raw)
    if m:
        desc = html.unescape(m.group(1)).strip()
    return {"url": url, "title": title, "published_dt": pub,
            "published": pub.astimezone(DH).isoformat() if pub else None,
            "summary": desc or body[:300], "body_text": body[:12000],
            "source": domain_source(url)}

def collect_day(day):
    d = datetime.fromisoformat(day)
    nxt = (d + timedelta(days=1)).date().isoformat()
    dayname = d.day
    print(f"== {day} ==", flush=True)
    indir = RUNS / day
    indir.mkdir(parents=True, exist_ok=True)
    ds = ds_urls_for(day); pa = pa_urls_for(day)
    print(f"  DS sitemap: {len(ds)} urls; PA sitemap: {len(pa)} urls", flush=True)
    bing = bing_for(day, dayname)
    print(f"  Bing date-filtered: {len(bing)} items", flush=True)
    disc = google_discovery(day, nxt)
    print(f"  Google News discovery: {len(disc)} items", flush=True)
    (indir / f"discovery-{day}.json").write_text(
        json.dumps({"date": day, "count": len(disc), "items": disc}, indent=2, ensure_ascii=False), encoding="utf-8")
    # unique direct urls to fetch bodies for
    urls = {}
    for u in ds:
        urls[u] = {"title": "", "url": u, "source": "The Daily Star", "published": None,
                   "summary": "", "found_via": "daily-star-sitemap"}
    for u in pa:
        urls[u] = {"title": "", "url": u, "source": "Prothom Alo English", "published": None,
                   "summary": "", "found_via": "prothom-alo-sitemap"}
    for b in bing:
        urls.setdefault(b["url"], b)
    print(f"  unique direct urls to fetch: {len(urls)}", flush=True)
    articles, dropped = [], {"wrong_date": 0, "no_date": 0, "fetch_failed": 0, "no_body": 0}
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {ex.submit(extract_article, u): u for u in urls}
        for fut in as_completed(futs):
            u = futs[fut]
            try:
                r = fut.result()
            except Exception as e:
                dropped["fetch_failed"] += 1; continue
            if r.get("body_error"):
                dropped["fetch_failed"] += 1; continue
            if not r.get("published_dt"):
                dropped["no_date"] += 1; continue
            if dhaka_date(r["published_dt"]) != day:
                dropped["wrong_date"] += 1; continue
            if len(r.get("body_text", "")) < 200:
                dropped["no_body"] += 1; continue
            base = urls[u]
            articles.append({"title": r["title"] or base.get("title", ""),
                             "url": u, "source": r["source"],
                             "section": "", "published": r["published"],
                             "summary": r["summary"], "found_via": base.get("found_via", "sitemap"),
                             "body_text": r["body_text"]})
    articles.sort(key=lambda a: (a["source"], a["title"]))
    (indir / f"articles-{day}.json").write_text(
        json.dumps({"date": day, "collected": len(articles), "articles": articles},
                   indent=2, ensure_ascii=False), encoding="utf-8")
    (indir / f"freshness-{day}.json").write_text(
        json.dumps({"date": day, "ds_sitemap_urls": len(ds), "pa_sitemap_urls": len(pa),
                    "bing_items": len(bing), "google_discovery": len(disc),
                    "unique_direct_urls": len(urls), "kept": len(articles),
                    "dropped": dropped}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  KEPT {len(articles)} articles for {day} (dropped {dropped})", flush=True)
    from collections import Counter
    print("  by source:", dict(Counter(a['source'] for a in articles)), flush=True)
    return len(articles)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None)
    args = ap.parse_args()
    days = [args.date] if args.date else [f"2026-11-0{i}" for i in range(1, 7)]
    for day in days:
        collect_day(day)

if __name__ == "__main__":
    main()
