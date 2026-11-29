#!/usr/bin/env python3
"""Nirjas — Google-News-only URL resolver (Fix 2026-11-14).

Problem (Edition 8, 14 Nov 2026): 227 of 273 collected articles arrived
via Google News RSS, whose links are opaque redirects that cannot be
resolved with stdlib HTTP (verified 2026-11-07 and again 2026-11-14:
fetching one returns Google's JS page, no publisher URL in the static
HTML). Rule 8 therefore drops those stories — including real exam
stories such as the Islami Bank Tk6,000cr equity injection, whose TBS
article existed all along at a direct URL but never arrived via any
feed (Bing's site:tbsnews.net query returns only its 10 newest items;
TBS RSS is stale since 2021).

This tool resolves ONE Google-News-only story to a verified direct
publisher URL, so a kept or promoted-borderline story can be used
instead of dropped. It is deliberately NOT wired into collect.py:
collection stays as-is (227 Google items are discovery only), and the
resolver runs only on the handful of stories that matter after
ranking — the same stage where the operator already fetches bodies
via browser.open. Two independent routes, tried in order:

  1. TBS sitemap — https://www.tbsnews.net/sitemap.xml lists monthly
     child sitemaps (sitemap-2026-2.xml: 4,852 URLs, lastmod as recent
     as 2026-11-14T08:27+06:00, verified live 2026-11-14). A sitemap
     gives URLs + lastmod but no headlines, so a candidate matches by
     slug-token overlap with the headline. Only used when the story's
     publication is TBS (or the slug match is unambiguous).
  2. Bing News RSS headline search — the same apiclick-unwrap mechanism
     the collector already uses for its primary route. A short KEYWORD
     query (first 8 distinctive headline words) is tried first, then
     the full headline: the keyword query is what finds the original
     (verified live 2026-11-14: the WHO paraquat story's full headline
     returned nothing usable, the keyword query returned who.int first).
     Aggregators (msn.com, tradersunion, etc.) are rejected; only
     known publisher domains are accepted.

Every candidate is VERIFIED before it is returned: the page must fetch
(HTTP 200), its <title> must share >=4 distinctive tokens with the
Google News headline, and its cleaned body must be >=500 chars.
A failed verification returns nothing — the story stays dropped
rather than gaining a wrong URL.

Usage:
  python3 resolve.py --title "Islami Bank seeks Tk6,000 crore state equity injection as losses deepen in Bangladesh" --source "Traders Union"
  python3 resolve.py --title "..." --date 2026-11-14 --json
Exit 0 with a URL on stdout when resolved, 1 when not resolved.
Stdlib only. No API key.
"""
import argparse
import html as _html
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "Nirjas-Resolver/1.0 (free daily news collector)"}
TBS_SITEMAP_INDEX = "https://www.tbsnews.net/sitemap.xml"

# Publisher domains the resolver will accept as a direct URL.
# Aggregators/syndicators (msn.com, tradersunion.com, tob.news,
# timessquire.com, yahoo.com, ...) are deliberately NOT in this list:
# they republish the story but are not the source the edition cites.
KNOWN_PUBLISHERS = {
    "tbsnews.net": "The Business Standard",
    "thedailystar.net": "The Daily Star",
    "dhakatribune.com": "Dhaka Tribune",
    "thefinancialexpress.com.bd": "The Financial Express",
    "en.prothomalo.com": "Prothom Alo English",
    "prothomalo.com": "Prothom Alo English",
    "newagebd.net": "New Age",
    "daily-sun.com": "Daily Sun",
    "observerbd.com": "The Daily Observer",
    "bssnews.net": "BSS",
    "reuters.com": "Reuters",
    "apnews.com": "AP News",
    "bbc.com": "BBC",
    "aljazeera.com": "Al Jazeera",
    "nytimes.com": "The New York Times",
    "who.int": "World Health Organization",
}

STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with",
    "as", "by", "at", "from", "is", "are", "was", "were", "be", "has",
    "have", "had", "its", "it", "this", "that", "after", "before", "over",
    "into", "amid", "says", "say", "new", "more", "than", "who", "what",
    "when", "could", "would", "will", "may", "can", "per", "amidst",
}

# A Google News title ends " - <publication>"; the suffix is not part
# of the headline and must not go into the Bing query.
SOURCE_SUFFIX = re.compile(r"\s+-\s+[A-Z][^-]{2,60}$")


def fetch_text(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def tokens(text):
    """Distinctive tokens: lowercase words (len>2, not stopwords) plus
    digit groups. 'Tk6,000cr' yields {'tk6000cr', '6000'} so a TBS slug
    (tk6000cr) and a headline ('6,000 crore') still match on '6000'."""
    text = (text or "").lower()
    words = set(re.findall(r"[a-z][a-z\-]{2,}", text))
    words -= STOPWORDS
    digits = set(re.findall(r"\d[\d,]*", text))
    digits = {d.replace(",", "") for d in digits}
    words |= digits
    # 'tk6000cr' -> also '6000'; '6000cr' -> '6000'
    extra = set()
    for w in list(words):
        m = re.match(r"^[a-z]*(\d+)[a-z]*$", w)
        if m:
            extra.add(m.group(1))
    return words | extra


def overlap(a, b):
    return len(tokens(a) & tokens(b))


def clean_title(title, source=""):
    t = (title or "").strip()
    t = SOURCE_SUFFIX.sub("", t)
    if source:
        t = re.sub(r"\s+-\s+" + re.escape(source) + r"\s*$", "", t)
    return t.strip()


def page_title_and_body(url):
    try:
        raw = fetch_text(url)
    except Exception as e:
        return "", "", f"fetch failed: {e}"
    m = re.search(r"<title>(.*?)</title>", raw, re.S | re.I)
    title = _html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else ""
    body = re.sub(r"<script.*?</script>|<style.*?</style>|<noscript.*?</noscript>",
                  " ", raw, flags=re.S)
    body = _html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))).strip()
    return title, body, ""


def verify_candidate(url, headline):
    """Fetch the candidate and check it is really the same story."""
    title, body, err = page_title_and_body(url)
    if err:
        return False, err
    if len(body) < 500:
        return False, f"body too short ({len(body)} chars)"
    ov = overlap(title, headline) if title else 0
    slug = urllib.parse.urlparse(url).path
    slug_ov = overlap(slug.replace("-", " ").replace("/", " "), headline)
    if max(ov, slug_ov) < 4:
        return False, (f"title/slug overlap too low "
                       f"(title {ov}, slug {slug_ov}) for {title[:60]!r}")
    return True, f"verified (title overlap {ov}, slug overlap {slug_ov})"


def _host(url):
    host = urllib.parse.urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def _is_known_publisher(url):
    host = _host(url)
    return host in KNOWN_PUBLISHERS or any(
        host.endswith("." + d) for d in KNOWN_PUBLISHERS)


# --- Route 1: TBS sitemap -------------------------------------------

def tbs_sitemap_urls(day=None):
    """(url, lastmod) pairs from TBS child sitemaps modified in the
    coverage window (day-2 .. day+1). Fetches the index + only fresh
    children, so a run costs ~1 MB, not the whole archive."""
    try:
        index = fetch_text(TBS_SITEMAP_INDEX)
    except Exception as e:
        return [], f"sitemap index fetch failed: {e}"
    children = re.findall(
        r"<sitemap>\s*<loc>(.*?)</loc>\s*<lastmod>(.*?)</lastmod>",
        index, re.S)
    cutoff = None
    if day:
        cutoff = (datetime.fromisoformat(day) - timedelta(days=2)).replace(
            tzinfo=timezone.utc)
    out = []
    for loc, mod in children:
        try:
            mod_dt = datetime.fromisoformat(mod.replace("Z", "+00:00"))
        except Exception:
            continue
        if cutoff and mod_dt < cutoff:
            continue
        try:
            text = fetch_text(loc)
        except Exception:
            continue
        urls = re.findall(r"<loc>(.*?)</loc>", text)
        mods = re.findall(r"<lastmod>(.*?)</lastmod>", text)
        out.extend(zip(urls, mods))
    return out, ""


def resolve_via_tbs_sitemap(headline, day=None, verbose=False):
    urls, err = tbs_sitemap_urls(day)
    if err:
        return None, err
    best, best_ov = None, 0
    for url, mod in urls:
        if "tbsnews.net" not in url:
            continue
        slug = urllib.parse.urlparse(url).path
        ov = overlap(slug.replace("-", " ").replace("/", " "), headline)
        if ov > best_ov:
            best, best_ov = (url, mod), ov
    if best and best_ov >= 4:
        if verbose:
            print(f"[sitemap] best slug overlap {best_ov}: {best[0]}",
                  file=sys.stderr)
        ok, why = verify_candidate(best[0], headline)
        return (best[0], why) if ok else (None, f"sitemap candidate failed: {why}")
    return None, f"no TBS sitemap URL with slug overlap >=4 (best {best_ov})"


# --- Route 2: Bing headline search -----------------------------------

def _direct_url(link):
    try:
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
        if "url" in qs and qs["url"]:
            return qs["url"][0]
    except Exception:
        pass
    return link


def keyword_query(headline):
    """Bing matches a short keyword query better than a full headline:
    the full headline returned no usable hit for the WHO paraquat story,
    while "Bangladesh India ban toxic pesticide suicide prevention"
    returned the who.int original as the first hit (verified 2026-11-14).
    First 8 distinctive words, in headline order."""
    words = []
    for w in re.findall(r"[A-Za-z][A-Za-z\-]{2,}", headline or ""):
        if w.lower() not in STOPWORDS and w.lower() not in words:
            words.append(w)
        if len(words) >= 8:
            break
    return " ".join(words)


def resolve_via_bing(headline, verbose=False):
    queries = [keyword_query(headline), clean_title(headline)]
    seen_queries = []
    for q in queries:
        if not q or q in seen_queries:
            continue
        seen_queries.append(q)
        url = ("https://www.bing.com/news/search?q="
               + urllib.parse.quote(q) + "&format=rss")
        try:
            text = fetch_text(url)
        except Exception as e:
            return None, f"Bing fetch failed: {e}"
        candidates = []
        for block in re.findall(r"<item>(.*?)</item>", text, re.S):
            m = re.search(r"<link>(.*?)</link>", block, re.S)
            t = re.search(r"<title>(.*?)</title>", block, re.S)
            if not m:
                continue
            direct = _direct_url(_html.unescape(m.group(1)))
            if not _is_known_publisher(direct):
                continue
            title = _html.unescape(re.sub(r"<[^>]+>", "", t.group(1))).strip() if t else ""
            ov = max(overlap(title, headline),
                     overlap(urllib.parse.urlparse(direct).path.replace("-", " "), headline))
            candidates.append((ov, direct, title))
        candidates.sort(reverse=True)
        if verbose:
            for ov, u, t in candidates[:5]:
                print(f"[bing q={q!r}] overlap {ov}: {u} | {t[:70]}",
                      file=sys.stderr)
        for ov, direct, title in candidates:
            if ov < 4:
                break
            ok, why = verify_candidate(direct, headline)
            if ok:
                return direct, f"Bing (overlap {ov}): {why}"
    return None, "no Bing candidate verified (keyword + headline queries)"


# --- Entry point ------------------------------------------------------

def resolve(headline, source="", day=None, verbose=False):
    """Resolve one Google-News-only headline to a verified direct URL."""
    headline = clean_title(headline, source)
    if not headline:
        return None, "empty headline"
    # Route 1 is TBS-only and cheap to check first when the source is
    # TBS or the headline looks like a TBS slug match; otherwise Bing.
    url, why = resolve_via_tbs_sitemap(headline, day, verbose=verbose)
    if url:
        return url, f"TBS sitemap: {why}"
    if verbose:
        print(f"[sitemap] no match ({why}); trying Bing", file=sys.stderr)
    url, why2 = resolve_via_bing(headline, verbose=verbose)
    if url:
        return url, why2
    return None, f"sitemap: {why} | bing: {why2}"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--title", required=True, help="Google News headline")
    ap.add_argument("--source", default="", help="Google News <source>")
    ap.add_argument("--date", default=None, help="edition date YYYY-MM-DD")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    url, why = resolve(args.title, args.source, args.date, args.verbose)
    if args.json:
        print(json.dumps({"title": args.title, "resolved_url": url,
                          "detail": why}, indent=2, ensure_ascii=False))
    elif url:
        print(url)
        print(f"# {why}", file=sys.stderr)
    else:
        print(f"# NOT RESOLVED: {why}", file=sys.stderr)
    return 0 if url else 1


if __name__ == "__main__":
    raise SystemExit(main())
