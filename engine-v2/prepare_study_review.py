"""Create an unreviewed exam selection worksheet from a retained engine run."""

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

from syllabus_suggestions import suggest_topics


def artifact_hashes(run_dir, edition_date):
    required = ("page", "articles", "questions", "vocab")
    optional = ("items", "exam-learning", "metadata-only")
    paths = [run_dir / f"{name}-{edition_date}.json" for name in required]
    paths.extend(path for name in optional
                 if (path := run_dir / f"{name}-{edition_date}.json").exists())
    return {path.name: sha256(path.read_bytes()).hexdigest() for path in paths}


def published_headwords(archive, edition_date):
    """Use the public index as the authority for previously used headwords."""
    index = json.loads((archive / "index.json").read_text(encoding="utf-8"))
    words = set()
    for entry in index["editions"]:
        if entry.get("status") != "published":
            continue
        day = date.fromisoformat(entry["edition_date"]).isoformat()
        if day >= edition_date:
            continue
        path = archive / f"data-{day}.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        if document.get("edition_date") != day or document.get("status") != "published":
            raise ValueError(f"published history does not match its index: {day}")
        words.update(word["Headword / phrase"] for word in document["words"])
    return words

def prepare(run_dir, edition_date, published_headwords):
    def load(name):
        return json.loads((run_dir / f"{name}-{edition_date}.json").read_text(encoding="utf-8"))

    hashes = artifact_hashes(run_dir, edition_date)
    page = load("page")
    vocab = load("vocab")
    articles_by_url = {
        article["url"]: article["id"] for article in load("articles")["articles"]
    }
    editorial = (page.get("editorial") or {}).get("item") or {}
    return {
        "edition_date": edition_date,
        "input_sha256": hashes,
        "editorial": {"url": editorial.get("url"), "central_claims_reviewed": False,
                      "bangla_reviewed": False, "prose": None},
        "stories": [{
            "story_id": item["id"], "headline_for_reference": item["headline"],
            "syllabus_suggestions": suggest_topics(item),
            "syllabus": {"fit": 0, "topic_id": "", "track_id": ""},
            "significance": 0, "learning_value": 0, "past_papers": [],
            "central_claims_reviewed": False, "bangla_reviewed": False, "prose": None,
        } for section in page["sections"].values() for item in section],
        "published_headwords": sorted(published_headwords),
        "vocabulary": [{
            "headword": word["Headword / phrase"],
            "story_id": articles_by_url.get(word["Direct source URL"]),
            "source_ref": word["Direct source URL"],
            "example": word["Original example"],
            "bangla_meaning": word["Bangla meaning"],
            "base_form_verified": False, "reusable": False,
            "exam_uses": [], "past_papers": [],
        } for word in vocab.get("word_candidates", vocab["words"])],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, type=date.fromisoformat)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--published-editions", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    day = args.date.isoformat()
    try:
        words = published_headwords(args.published_editions, day)
        worksheet = prepare(args.run_dir, day, words)
        with args.output.open("x", encoding="utf-8") as file:
            json.dump(worksheet, file, ensure_ascii=False, indent=2)
            file.write("\n")
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f"Could not prepare study review: {error}\n")


if __name__ == "__main__":
    main()
