#!/usr/bin/env python3
"""Recover from the most recent saved batch and flag it as stale.

Fallback uses the same v2 processing path and rechecks publisher rights.
The legacy collector is kept out of the automatic collection path.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS_DIR = HERE / "runs"

sys.path.insert(0, str(HERE))

FALLBACK_ENGINE = "nirjas-fallback"


def _load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False),
                    encoding="utf-8")
    return path


def latest_good_batch(runs_dir=None, before_date=None):
    """Most recent run dir with a usable articles file, or None.

    A batch counts as good when its articles file exists and holds
    >= 10 articles. Returns (date_str, Path) or (None, None).
    """
    rd = Path(runs_dir) if runs_dir else RUNS_DIR
    if not rd.is_dir():
        return None, None
    candidates = []
    for d in sorted(rd.iterdir()):
        if not d.is_dir() or not d.name[:4].isdigit():
            continue
        if before_date and d.name >= before_date:
            continue
        p = d / f"articles-{d.name}.json"
        if not p.exists():
            continue
        try:
            n = len(_load_json(p)["articles"])
        except Exception:
            continue
        if n >= 10:
            candidates.append((d.name, d))
    if not candidates:
        return None, None
    return candidates[-1]


def run_fallback(date, reason, outdir=None, editions_dir=None):
    """Rebuild from the most recent saved batch under current permissions."""
    outdir = Path(outdir) if outdir else RUNS_DIR / f"{date}-fallback"
    outdir.mkdir(parents=True, exist_ok=True)
    good_date, good_dir = latest_good_batch(RUNS_DIR, before_date=date)
    if good_date is None:
        raise RuntimeError("fallback failed: no earlier saved batch exists")
    articles = _load_json(good_dir / f"articles-{good_date}.json")["articles"]
    clusters_path = good_dir / f"clusters-{good_date}.json"
    clusters = _load_json(clusters_path)["clusters"] if clusters_path.is_file() else None
    info = {"reason": reason, "path": "stale-batch", "stale_from": good_date}
    print(f"[fallback] reusing STALE batch from {good_date} ({len(articles)} candidates)")
    from run_v2 import run_from_articles
    fallback_record = {"reason": reason, "path": info["path"],
                       "stale_from": info.get("stale_from")}
    # The converter + gate read articles-<date>.json (and clusters /
    # sources) from the run dir -- the main path writes them in Step 1,
    # so the fallback must write them here, or its convert fails on a
    # missing file (found by the 30 Nov 2026 proof run).
    _save_json(outdir / f"articles-{date}.json",
               {"date": date, "collected": len(articles),
                "articles": articles})
    if clusters is not None:
        _save_json(outdir / f"clusters-{date}.json",
                   {"date": date, "clusters": clusters})
    _save_json(outdir / f"sources-{date}.json",
               {"date": date, "sources": info.get("v1_sources", {}),
                "fallback": info["path"],
                "stale_from": info.get("stale_from")})
    stats = run_from_articles(date, articles, clusters, outdir,
                              stats={"collected": len(articles)},
                              engine_label=FALLBACK_ENGINE,
                              fallback=fallback_record, editions_dir=editions_dir)
    stats["fallback"] = info
    _save_json(outdir / f"fallback-{date}.json",
               {"date": date, "engine": FALLBACK_ENGINE, **info})
    return stats, outdir, info


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--date", required=True)
    ap.add_argument("--reason", default="manual fallback test")
    ap.add_argument("--out", default="",
                    help="fallback run dir (default runs/<date>-fallback)")
    ap.add_argument("--editions-dir", type=Path, help="published edition history")
    args = ap.parse_args(argv)
    stats, outdir, info = run_fallback(args.date, args.reason, editions_dir=args.editions_dir,
                                       outdir=args.out or None)
    print(json.dumps({"outdir": str(outdir), "info": info,
                      "stats": stats}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
