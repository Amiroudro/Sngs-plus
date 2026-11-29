"""Collect a parallel edition and prepare its review worksheet in scratch storage."""

import argparse
from datetime import date
import json
from pathlib import Path
import re
import subprocess

import rights_registry
from prepare_study_review import prepare
from run_v2 import run
from step10_vocab import load_previous_headwords


def source_readiness(registry):
    rows = []
    for host in sorted(registry["publishers"]):
        url = "https://" + host + "/"
        metadata, metadata_reason = rights_registry.metadata_decision(url, registry)
        body, body_reason = rights_registry.body_decision(url, registry)
        rows.append({"host": host, "metadata_allowed": metadata, "body_allowed": body,
                     "metadata_reason": metadata_reason, "body_reason": body_reason})
    return rows


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, type=date.fromisoformat)
    parser.add_argument("--published-editions", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    day = args.date.isoformat()

    try:
        repo = Path(__file__).resolve().parents[1]
        revision = subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True
        ).strip()
        if not re.fullmatch(r"[0-9a-f]{40}", revision):
            raise ValueError("the parallel run needs an identifiable Git checkout")
        dirty = subprocess.check_output(
            ["git", "-C", str(repo), "status", "--porcelain", "--", "engine-v2"], text=True
        )
        if dirty.strip():
            raise ValueError("commit changes to the engine before running the comparison")
        if not (args.published_editions / "index.json").is_file():
            raise ValueError("the canonical published-editions archive is missing its index")
        registry = rights_registry.load_registry()
        sources = source_readiness(registry)
        args.output.mkdir(parents=True)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(2, f"Parallel run cannot start: {error}\n")

    report = {"edition_date": day, "git_revision": revision, "sources": sources}
    report_path = args.output / "parallel-run.json"
    if not any(row["metadata_allowed"] and row["body_allowed"] for row in sources):
        report["status"] = "blocked_source_permissions"
        write_json(report_path, report)
        print("Parallel run blocked: no publisher has both metadata and body permissions.")
        return 1

    run_dir = args.output / "run"
    try:
        report["stats"] = run(day, fresh=True, output_dir=run_dir,
                              published_editions=args.published_editions)
        if not report["stats"].get("page_items"):
            report["status"] = "no_study_stories"
            return 1
        words, _ = load_previous_headwords(day, editions_dir=args.published_editions)
        write_json(args.output / "review-worksheet.json", prepare(run_dir, day, words))
        report["status"] = "awaiting_editorial_review"
        print("Parallel draft prepared for editorial review.")
        return 0
    except (OSError, ValueError, TypeError, KeyError) as error:
        report.update(status="pipeline_failed", error=str(error))
        print(f"Parallel run failed: {error}")
        return 1
    finally:
        write_json(report_path, report)


if __name__ == "__main__":
    raise SystemExit(main())
