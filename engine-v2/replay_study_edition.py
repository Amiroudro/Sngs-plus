"""Stage an exam-first edition from retained pipeline files and reviewed assessments."""

import argparse
from datetime import date
from pathlib import Path

from convert_to_app import convert, load_json, save_json
from prepare_study_review import artifact_hashes, published_headwords
from study_selection import build_selection_review


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, type=date.fromisoformat)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--assessments", required=True, type=Path)
    parser.add_argument("--published-editions", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)

    try:
        if args.output.exists():
            raise ValueError("choose a new output directory for every replay")
        edition_date = args.date.isoformat()
        candidates = load_json(args.assessments)
        if candidates.get("edition_date") != edition_date:
            raise ValueError("reviewed assessments must match the edition date")
        page = load_json(args.run_dir / f"page-{edition_date}.json")
        editorial = (page.get("editorial") or {}).get("item") or {}
        editorial_review = candidates.get("editorial", {})
        if (
            not editorial.get("url")
            or editorial_review.get("url") != editorial["url"]
            or editorial_review.get("central_claims_reviewed") is not True
            or editorial_review.get("bangla_reviewed") is not True
            or editorial_review.get("review_reasons")
        ):
            raise ValueError("the separate editorial needs evidence and Bangla review")
        candidates["published_headwords"] = published_headwords(args.published_editions, edition_date)
        review = build_selection_review(candidates, max_stories=14)
        review["story_shortfall"] = max(0, 11 - len(review["briefing_story_ids"]))
        args.output.mkdir(parents=True)
        save_json(args.output / "study-selection.json", review)
        if review["story_shortfall"] or review["vocabulary_shortfall"]:
            print("Replay held. See study-selection.json for story and vocabulary shortfalls.")
            return 1

        if candidates.get("input_sha256") != artifact_hashes(args.run_dir, edition_date):
            raise ValueError("retained run files differ from the editorial worksheet")

        # Select from the existing Step 10 records so every quiz and UI field
        # retains the established app format.
        vocab_file = args.run_dir / f"vocab-{edition_date}.json"
        vocab = load_json(vocab_file)
        records = {str(word["Headword / phrase"]).strip().casefold(): word
                   for word in vocab.get("word_candidates", vocab["words"])}
        articles = load_json(args.run_dir / f"articles-{edition_date}.json")
        article_urls = {article["id"]: article["url"] for article in articles["articles"]}
        selected_words = []
        for word in review["vocabulary"]:
            key = str(word["headword"]).strip().casefold()
            if key not in records:
                raise ValueError(f"reviewed headword missing from Step 10 output: {key}")
            record = records[key]
            if (
                word["example"] != record.get("Original example")
                or word["bangla_meaning"] != record.get("Bangla meaning")
                or word["source_ref"] != record.get("Direct source URL")
                or word["source_ref"] != article_urls.get(word["story_id"])
            ):
                raise ValueError(f"reviewed example, meaning or source differs from run: {key}")
            selected_words.append(record)
        selected_ids = set(review["briefing_story_ids"])
        prose = {item["story_id"]: item.get("prose") for item in candidates["stories"]
                 if item["story_id"] in selected_ids}
        if not all(prose.values()) or not editorial_review.get("prose"):
            raise ValueError("each selected story and editorial needs reviewed bilingual prose")
        report, _, _, _ = convert(
            edition_date, args.run_dir, args.output / "app-format",
            learning_modules=True, reviewed_story_ids=review["briefing_story_ids"],
            reviewed_words=selected_words, reviewed_prose=prose,
            reviewed_editorial_prose=editorial_review["prose"],
        )
        return int(any(not check["ok"] for check in report["self_checks"]))
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"Replay failed: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
