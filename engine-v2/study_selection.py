"""Rank reviewed study candidates against the app's independent exam rubric."""

import argparse
import json
import unicodedata
from pathlib import Path


def _points(value, limit, label):
    if type(value) is not int or not 0 <= value <= limit:
        raise ValueError(f"{label} must be an integer from 0 to {limit}")
    return value


def _verified_paper(reference):
    return (
        reference.get("verified") is True
        and bool(reference.get("exam", "").strip())
        and type(reference.get("year")) is int
        and bool(reference.get("question_ref", "").strip())
        and bool(reference.get("connection", "").strip())
    )


def assess_story(candidate):
    """Use explicit assessments; publisher count has no effect on study value."""
    syllabus = candidate.get("syllabus", {})
    fit = _points(syllabus.get("fit", 0), 4, "syllabus fit")
    if fit and not (syllabus.get("topic_id") and syllabus.get("track_id")):
        raise ValueError("syllabus fit requires a topic and exam track")
    references = [
        paper for paper in candidate.get("past_papers", []) if _verified_paper(paper)
    ]
    components = {
        "syllabus_fit": fit,
        "past_paper_relevance": 2 if references else 0,
        "significance": _points(candidate["significance"], 2, "significance"),
        "learning_value": _points(candidate["learning_value"], 2, "learning value"),
    }
    score = sum(components.values())
    reasons = list(candidate.get("review_reasons", []))
    if candidate.get("central_claims_reviewed") is not True:
        reasons.append("central_claims_need_review")
    if candidate.get("bangla_reviewed") is not True:
        reasons.append("bangla_needs_review")
    treatment = "archive_only"
    for minimum, level in ((8, "full_study_note"), (5, "concise_study_note"),
                           (2, "short_factual_note")):
        if score >= minimum:
            treatment = level
            break
    return {
        "story_id": candidate["story_id"],
        "exam_relevance_score_0_10": score,
        "components": components,
        "syllabus": syllabus,
        "verified_past_papers": references,
        "treatment": treatment,
        "review_reasons": reasons,
    }


def _headword_key(value):
    return unicodedata.normalize("NFKC", value).strip().casefold()


def _word_rejection(word, story_ids, seen):
    key = _headword_key(word["headword"])
    if not key or word.get("base_form_verified") is not True:
        return "base_form_unverified"
    if key in seen:
        return "already_used"
    if word.get("story_id") not in story_ids:
        return "story_not_eligible"
    if not all(word.get(field, "").strip()
               for field in ("source_ref", "example", "bangla_meaning")):
        return "missing_study_context"
    if word.get("reusable") is not True:
        return "insufficient_exam_value"
    papers = word.get("past_papers", [])
    uses = word.get("exam_uses", [])
    if not (any(map(_verified_paper, papers)) or any(
        use.get("verified") is True and use.get("skill", "").strip()
        and use.get("reason", "").strip() for use in uses
    )):
        return "insufficient_exam_value"
    return None


def build_selection_review(payload, *, max_stories=15):
    """Prepare an ordered briefing and auditable vocabulary shortlist."""
    stories = [assess_story(candidate) for candidate in payload["stories"]]
    if len({story["story_id"] for story in stories}) != len(stories):
        raise ValueError("story IDs must be unique")
    stories.sort(key=lambda story: (
        -story["exam_relevance_score_0_10"],
        -story["components"]["syllabus_fit"],
        story["story_id"],
    ))
    eligible = [story["story_id"] for story in stories
                if not story["review_reasons"] and story["exam_relevance_score_0_10"] >= 5]
    briefing = eligible[:max_stories]
    seen = {_headword_key(word) for word in payload["published_headwords"]}
    words = []
    rejected = []
    story_ids = set(briefing)
    for word in payload["vocabulary"]:
        rejection = _word_rejection(word, story_ids, seen)
        if rejection:
            rejected.append({"headword": word["headword"], "reason": rejection})
        elif len(words) < 20:
            words.append(word)
            seen.add(_headword_key(word["headword"]))
    return {
        "briefing_story_ids": briefing,
        "story_shortfall": max(0, 12 - len(briefing)),
        "story_assessments": stories,
        "vocabulary": words,
        "vocabulary_shortfall": 20 - len(words),
        "rejected_vocabulary": rejected,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="reviewed candidate JSON")
    args = parser.parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    print(json.dumps(build_selection_review(payload), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
