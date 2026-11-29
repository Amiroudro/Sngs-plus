#!/usr/bin/env python3
"""run_v2 — full v2 pipeline dry run (Steps 1-10) for one edition date.

Reads the Step 1 batch for <date> (or collects fresh with --fresh),
then runs every step in order and writes the edition JSON + per-step
outputs to engine-v2/runs/<date>/.

Pipeline:
  Step 1 articles -> Step 2 prefilter -> Step 3 decide (cluster mains
  ONLY) -> Step 4 fetch bodies for kept + extract facts -> Step 5
  check (drop/mark) -> Step 6 Bangla lines -> Step 7 daily page ->
  Step 8 questions -> Step 9 SRS cards -> Step 10 vocabulary.

Nothing is published. v1 is never touched. Run:
  python3 run_v2.py --date 2026-11-14 [--fresh]
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from run_state import RunState, artifact_manifest, atomic_write_json, sha256_file
from step2_prefilter import prefilter_batch, write_log
from step3_decide import decide_batch, score_editorial
from step1_collect import fetch_bodies_for_kept, pick_main, resolve_slug_titles
import common  # noqa: E402  (parse_pubdate for editorial tie-breaks)
from step4_facts import extract_facts, render_facts_en
from step5_check import check as step5_check
from step6_style import render_bangla
from step7_page import build_page
from step8_questions import questions_for_item, analytical_for_items
from step9_study import build_cards
from step10_vocab import build_vocab

# One static GK fact for the footer (style-guide device). The app
# should rotate this per edition; the engine only needs one true,
# evergreen fact here.
GK_FACT = ("বাংলাদেশের জাতীয় সংগীত 'আমার সোনার বাংলা' — "
           "রচয়িতা রবীন্দ্রনাথ ঠাকুর।")


def _load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(path, data)
    return path


def _metadata_only_record(decision, article):
    """Keep permitted bibliographic metadata when body processing is unavailable."""
    error = str(article.get("body_error") or "").lower()
    if "robots" in error:
        status = "body_blocked_by_robots"
    elif "rights" in error or "licence" in error or "license" in error:
        status = "metadata_only_body_not_licensed"
    else:
        status = "body_fetch_failed"
    return {
        "id": decision.get("id") or article.get("id", ""),
        "headline": article.get("title", ""),
        "source": article.get("source", ""),
        "url": article.get("url", ""),
        "published": article.get("published", ""),
        "archive_status": status,
        "study_note_status": "not_generated",
    }


def _item_status(facts):
    """Item status from its facts: the first non-happened status wins,
    else happened (the script: every kept item gets exactly one label)."""
    for f in facts:
        if f.get("status") and f["status"] != "happened":
            return f["status"]
    return "happened"


def _pub_date(raw):
    """Article date as YYYY-MM-DD from any pub-date format.

    The old code sliced the first 10 characters, which is only
    correct for ISO dates — an RFC-2822 date ("Sat, 14 Nov 2026
    02:00:00 GMT", as The Financial Express publishes) came out as
    "Sat, 14 No" and leaked into page dates, at-a-glance lines and
    focus paragraphs. Parse properly; "" when unparseable.
    """
    dt = common.parse_pubdate(raw or "")
    return dt.strftime("%Y-%m-%d") if dt is not None else ""


def pick_editorial(editorial_articles, date):
    """Best editorial of the day for the মতামত slot (Decision 2):
    scored with the news rubric except the opinion-reject does not
    apply; needs score >= 2. Highest score wins; ties go to the
    earliest published. Returns {"item": {...}|None, "empty_reason"}.
    The item carries headline/source/url/summary only — never full
    opinion text."""
    if not editorial_articles:
        return {"item": None,
                "empty_reason": "আজ কোনো সম্পাদকীয় পাওয়া যায়নি।"}
    scored = []
    for art in editorial_articles:
        dec = score_editorial(art)
        if dec["decision"] != "keep" or dec["score"] < 2:
            continue
        pub = common.parse_pubdate(art.get("published") or "")
        scored.append((dec, art, pub))
    if not scored:
        return {"item": None,
                "empty_reason":
                    "আজ কোনো সম্পাদকীয় নির্ধারিত মান পূরণ করেনি।"}
    # Highest score first; earliest published breaks ties (undated last).
    scored.sort(key=lambda t: (-t[0]["score"],
                               t[2] or datetime_max()))
    dec, art, _ = scored[0]
    return {"item": {"headline": (art.get("title") or "").strip(),
                     "source": art.get("source", ""),
                     "url": art.get("url", ""),
                     "summary": (art.get("summary") or "").strip(),
                     "score": dec["score"],
                     "topic_primary": dec["topic_primary"]},
            "empty_reason": ""}


def datetime_max():
    from datetime import datetime, timezone
    return datetime.max.replace(tzinfo=timezone.utc)


def run(date, fresh=False, resume=False):
    outdir = HERE / "runs" / date
    outdir.mkdir(parents=True, exist_ok=True)
    run_state = RunState(outdir)
    stats = {}

    # ---- Step 1 ------------------------------------------------------
    articles_path = outdir / f"articles-{date}.json"
    fresh_clusters = None
    clusters_artifact = outdir / f"clusters-{date}.json"
    sources_artifact = outdir / f"sources-{date}.json"
    rights_ledger = HERE / "state" / "source_rights.json"
    collect_inputs = {
        "date": date,
        "collector_sha256": sha256_file(HERE / "step1_collect.py"),
        "rights_policy_sha256": sha256_file(HERE / "rights_registry.py"),
        "rights_ledger_sha256": sha256_file(rights_ledger) if rights_ledger.is_file() else "missing",
        "source_state_sha256": sha256_file(HERE / "state" / "sources.json")
            if (HERE / "state" / "sources.json").is_file() else "missing",
        "source_inventory_sha256": sha256_file(HERE / "SOURCES.md")
            if (HERE / "SOURCES.md").is_file() else "missing",
        "common_transport_sha256": sha256_file(HERE / "common.py"),
    }
    can_resume_collection = (
        resume and run_state.reusable("collect", collect_inputs)
        and articles_path.is_file() and clusters_artifact.is_file()
        and sources_artifact.is_file()
    )
    if can_resume_collection:
        fresh_clusters = _load_json(clusters_artifact).get("clusters", [])
        print("[run] step1 resumed from verified checkpoint; rights ledger and collector fingerprints match")
    elif fresh or resume or not articles_path.exists():
        from step1_collect import collect as step1_collect
        run_state.record_stage("collect", "running", inputs=collect_inputs)
        try:
            kept, report, fresh_clusters, meta = step1_collect(date, bodies=False)
            _save_json(articles_path, {"date": date, "collected": len(kept), "articles": kept})
            _save_json(clusters_artifact, {"date": date, "clusters": fresh_clusters})
            _save_json(sources_artifact, {"date": date, "sources": report})
            run_state.record_stage("collect", "complete", inputs=collect_inputs,
                                   outputs=[articles_path, clusters_artifact, sources_artifact],
                                   metrics={"articles": len(kept), "routes": len(report)})
            print(f"[run] step1 fresh collect: {len(kept)} articles")
        except Exception as exc:
            run_state.record_stage("collect", "failed", inputs=collect_inputs, error=exc)
            raise
    data = _load_json(articles_path)
    if sources_artifact.is_file():
        source_data = _load_json(sources_artifact)
        for source_id, source_info in (source_data.get("sources") or {}).items():
            if not isinstance(source_info, dict):
                continue
            run_state.update_source_health(
                source_id, status=source_info.get("status", "unknown"),
                items=source_info.get("items", 0), method=source_info.get("method", ""),
                last_success=source_info.get("last_success"),
                latest_item=source_info.get("latest_item"))
    articles = data["articles"]
    stats["collected"] = len(articles)

    # ---- Editorial split (Decision 2) --------------------------------
    # Opinion/editorial items never enter the news flow: they are
    # scored separately for the মতামত slot and excluded from
    # clusters, prefilter and Step 3.
    editorial_articles = [a for a in articles
                          if (a.get("section") or "").lower() == "editorial"
                          or a.get("found_via") == "editorial"]
    editorial_ids = {a["id"] for a in editorial_articles}
    articles = [a for a in articles if a["id"] not in editorial_ids]
    stats["editorial_collected"] = len(editorial_articles)

    # Clusters: prefer the file Step 1 wrote; else every article is its own main.
    clusters_path = outdir / f"clusters-{date}.json"
    if fresh_clusters is not None:
        clusters = fresh_clusters
    elif clusters_path.exists():
        clusters = _load_json(clusters_path)["clusters"]
    else:
        clusters = [{"members": [a["id"]], "main_id": a["id"], "size": 1}
                    for a in articles]
    # Filter clusters to news members only (an editorial member must
    # never become a Step 3 main); re-pick the main where the old
    # main was editorial.
    by_id = {a["id"]: a for a in articles}
    news_clusters = []
    for c in clusters:
        members = [m for m in c.get("members", [])
                   if m not in editorial_ids and m in by_id]
        if not members:
            continue
        main_id = c.get("main_id")
        if main_id not in members:
            main_id = pick_main([by_id[m] for m in members])["id"]
        news_clusters.append({"members": members, "main_id": main_id,
                              "size": len(members)})
    clusters = news_clusters
    mains = {c["main_id"] for c in clusters}
    stats["clusters"] = len(clusters)
    main_articles = [by_id[m] for m in sorted(mains) if m in by_id]
    # Safety net: a re-picked main (the old main was editorial) may
    # still carry a slug title — resolve it now, before Step 3
    # decides. Normally a no-op: collect() already resolved every
    # main, so this fetches nothing.
    _r_res, _r_fail, _r_secs = resolve_slug_titles(main_articles, clusters)
    if _r_res or _r_fail:
        print(f"[run] title safety net: {_r_res} resolved, "
              f"{_r_fail} kept slug ({_r_secs:.1f}s)")
    print(f"[run] step1: {len(articles)} news articles in "
          f"{len(clusters)} clusters; "
          f"{len(editorial_articles)} editorial articles set aside")

    # ---- Step 2 ------------------------------------------------------
    prefilter_inputs = {
        "date": date,
        "articles_sha256": sha256_file(articles_path),
        "pipeline_code_sha256": sha256_file(__file__),
        "prefilter_code_sha256": sha256_file(HERE / "step2_prefilter.py"),
        "rules_sha256": sha256_file(HERE / "rules" / "RULES.md"),
    }
    prefiltered_path = outdir / f"prefiltered-{date}.json"
    prefilter_log_path = outdir / f"prefilter-log-{date}.md"
    if resume and run_state.reusable("step2_prefilter", prefilter_inputs):
        prefilter_doc = _load_json(prefiltered_path)
        prefiltered = prefilter_doc.get("articles", [])
        deprioritised = prefilter_doc.get("deprioritised", 0)
        log = []
        run_state.event("stage_reused", stage="step2_prefilter",
                        output=prefiltered_path.name)
    else:
        run_state.record_stage("step2_prefilter", "running", inputs=prefilter_inputs)
        prefiltered, log = prefilter_batch(articles)
        _save_json(prefiltered_path, {"date": date, "articles": prefiltered,
                                      "deprioritised": len(log)})
        prefilter_log_path = write_log(log, date, outdir)
        deprioritised = len(log)
        run_state.record_stage(
            "step2_prefilter", "complete", inputs=prefilter_inputs,
            outputs=[prefiltered_path, prefilter_log_path],
            metrics={"deprioritised": deprioritised,
                     "retained": len(prefiltered)})
    stats["deprioritised"] = deprioritised
    print(f"[run] step2: {deprioritised} deprioritised (logged, none deleted)")

    # ---- Step 3 (cluster mains only) ---------------------------------
    decisions_path = outdir / f"decisions-{date}.json"
    decision_inputs = {
        "date": date,
        "articles_sha256": sha256_file(articles_path),
        "pipeline_code_sha256": sha256_file(__file__),
        "clusters_sha256": sha256_file(clusters_path) if clusters_path.is_file() else "missing",
        "decision_code_sha256": sha256_file(HERE / "step3_decide.py"),
        "rules_sha256": sha256_file(HERE / "rules" / "RULES.md"),
    }
    if resume and run_state.reusable("step3_decisions", decision_inputs):
        decisions = _load_json(decisions_path).get("decisions", [])
        run_state.event("stage_reused", stage="step3_decisions",
                        output=decisions_path.name)
    else:
        run_state.record_stage("step3_decisions", "running", inputs=decision_inputs)
        decisions = decide_batch(main_articles)
        _save_json(decisions_path, {"date": date, "decided": len(decisions),
                                    "decisions": decisions})
        dist = Counter(d["decision"] for d in decisions)
        run_state.record_stage("step3_decisions", "complete",
                               inputs=decision_inputs, outputs=[decisions_path],
                               metrics=dict(dist))
    dist = Counter(d["decision"] for d in decisions)
    stats["decisions"] = dict(dist)
    print(f"[run] step3: decided {len(decisions)} mains -> {dict(dist)}")
    kept = [d for d in decisions if d["decision"] == "keep"]
    maybe = [d for d in decisions if d["decision"] == "maybe"]
    print(f"[run] step3: keep={len(kept)} maybe={len(maybe)} "
          f"reject={dist.get('reject', 0)}")

    # ---- Step 4 (bodies for kept only, then facts) -------------------
    body_stage_inputs = {
        "date": date,
        "decisions_sha256": sha256_file(outdir / f"decisions-{date}.json"),
        "rights_ledger_sha256": sha256_file(rights_ledger) if rights_ledger.is_file() else "missing",
    }
    run_state.record_stage("step4_body_fetch_and_facts", "running",
                           inputs=body_stage_inputs)
    kept_articles = [dict(by_id[d["id"]]) for d in kept]
    ok, tried = fetch_bodies_for_kept(kept_articles)
    stats["bodies"] = {"ok": ok, "tried": tried}
    print(f"[run] step4: bodies fetched {ok}/{tried} kept articles")
    items = []
    metadata_only_records = []
    no_body = 0
    for dec, art in zip(kept, kept_articles):
        if not art.get("body_text"):
            no_body += 1
            metadata_only_records.append(_metadata_only_record(dec, art))
            continue
        art = dict(art)
        art["topic_primary"] = dec["topic_primary"]
        extracted = extract_facts(art)
        items.append({"id": dec["id"], "headline": art["title"],
                      "score": dec["score"],
                      "topic_primary": dec["topic_primary"],
                      "topic_secondary": dec.get("topic_secondary", ""),
                      "decision": dec, "article": art,
                      "facts_raw": extracted["facts"],
                      "why_important": extracted["why_important"]})
    stats["no_body_dropped"] = 0
    stats["no_body_metadata_only"] = no_body
    metadata_archive_path = _save_json(
        outdir / f"metadata-only-{date}.json",
        {"date": date, "record_type": "metadata_only",
         "study_notes_available": False, "items": metadata_only_records})
    stats["metadata_only_records"] = len(metadata_only_records)
    run_state.record_stage(
        "step4_body_fetch_and_facts", "complete", inputs=body_stage_inputs,
        outputs=[metadata_archive_path],
        metrics={"bodies_ok": ok, "bodies_tried": tried,
                 "items_with_facts": len(items), "metadata_only": no_body})
    print(f"[run] step4: {len(items)} items with facts "
          f"({no_body} kept items dropped: no body text)")

    # ---- Step 5 (check) + Step 6 (Bangla) ----------------------------
    step5_inputs = {"date": date, "decisions_sha256": sha256_file(outdir / f"decisions-{date}.json")}
    run_state.record_stage("step5_check_and_render", "running", inputs=step5_inputs)
    final_items = []
    step5_records = []
    dropped_few_facts = 0
    marked_verify = 0
    for it in items:
        res = step5_check({"id": it["id"], "facts": it["facts_raw"]},
                          it["article"]["body_text"])
        if res["action"] == "drop":
            step5_records.append({"item_id": it["id"], "action": "drop",
                                  "failures": res["failures"],
                                  "facts_kept": res["facts_kept"]})
            dropped_few_facts += 1
            continue
        if res["action"] == "verify":
            marked_verify += 1
        kept_facts = it["facts_raw"][:res["facts_kept"]] \
            if res["facts_kept"] < len(it["facts_raw"]) else it["facts_raw"]
        # The checker drops specific failed facts (named in failures),
        # not necessarily trailing ones — rebuild the kept set exactly.
        dropped_whats = {f["fact"] for f in res["failures"]}
        kept_facts = [f for f in it["facts_raw"]
                      if f["what"] not in dropped_whats]
        if len(kept_facts) < 2:
            step5_records.append({"item_id": it["id"], "action": "drop",
                                  "failures": res["failures"],
                                  "facts_kept": len(kept_facts)})
            dropped_few_facts += 1
            continue
        rendered = render_bangla(kept_facts, it["topic_primary"])
        final_items.append({
            "id": it["id"],
            "headline": it["headline"],
            "score": it["score"],
            "topic_primary": it["topic_primary"],
            "topic_secondary": it["topic_secondary"],
            "status": _item_status(kept_facts),
            "facts": kept_facts,
            # Proposal 8: English fact list for every story — same
            # verified facts, rendered in English (glossary-based for
            # Bangla-language articles), quote-checked the same way.
            "facts_en": render_facts_en(kept_facts,
                                         it["article"]["body_text"]),
            "fact_lines": rendered["bangla_lines"],
            "why_important": it["why_important"],
            "why_important_bn": rendered["why_important_bn"],
            "sources": [{"name": it["article"]["source"],
                         "url": it["article"]["url"]}],
            "url": it["article"]["url"],
            "source": it["article"]["source"],
            # Lead image URL (og:image) captured by Step 1 for
            # fetched cluster mains; "" for feed-titled mains (never
            # fetched) and for pages with no og:image. URL only —
            # never a downloaded file.
            "image_url": it["article"].get("image_url", "") or "",
            "date": _pub_date(it["article"].get("published", "")),
            "published": it["article"].get("published", ""),
            "body_text": it["article"]["body_text"],
            "check": res["action"],
        })
        step5_records.append({"item_id": it["id"], "action": res["action"],
                              "failures": res["failures"],
                              "facts_kept": len(kept_facts)})
    # Persisted Step 5 evidence (v2 publish gate check 3 reads this
    # file; a missing file is a FAIL). Re-running Step 5 from
    # re-fetched bodies is not a substitute — it would check
    # different text than the edition was built from.
    step5_path = _save_json(outdir / f"step5-{date}.json",
               {"date": date, "items": step5_records})
    run_state.record_stage("step5_check_and_render", "complete", inputs=step5_inputs, outputs=[step5_path], metrics={"final_items": len(final_items), "dropped": dropped_few_facts, "verify": marked_verify})
    stats["step5_dropped"] = dropped_few_facts
    stats["step5_verify"] = marked_verify
    stats["final_items"] = len(final_items)
    print(f"[run] step5: {dropped_few_facts} dropped (<2 facts), "
          f"{marked_verify} marked যাচাই করুন, {len(final_items)} items kept")
    print(f"[run] step6: Bangla lines rendered for {len(final_items)} items")

    # ---- Editorial slot (Decision 2) ---------------------------------
    editorial_slot = pick_editorial(editorial_articles, date)
    stats["editorial"] = {
        "filled": editorial_slot["item"] is not None,
        "headline": (editorial_slot["item"] or {}).get("headline", ""),
        "reason": editorial_slot["empty_reason"],
    }
    print(f"[run] editorial slot: "
          f"{'filled: ' + stats['editorial']['headline'] if stats['editorial']['filled'] else 'empty (' + stats['editorial']['reason'] + ')'}")

    # ---- Step 7 (daily page, max 15) ---------------------------------
    run_state.record_stage("step7_page", "running", inputs={"date": date, "final_items": len(final_items)})
    maybe_items = [{"title": by_id[d["id"]]["title"],
                    "url": by_id[d["id"]]["url"],
                    "source": by_id[d["id"]]["source"]} for d in maybe]
    page = build_page(date, final_items, maybe_items, gk_fact=GK_FACT,
                      editorial=editorial_slot)
    page_path = _save_json(outdir / f"page-{date}.json", page)
    run_state.record_stage("step7_page", "complete", inputs={"date": date, "final_items": len(final_items)}, outputs=[page_path], metrics={"items": sum(len(v) for v in page["sections"].values())})
    stats["page_items"] = sum(len(v) for v in page["sections"].values())
    stats["page_maybe"] = len(page.get("maybe_items", []))
    print(f"[run] step7: page has {stats['page_items']} full items, "
          f"{stats['page_maybe']} maybe items")

    # ---- Step 8 (questions) ------------------------------------------
    run_state.record_stage("step8_questions", "running", inputs={"date": date, "final_items": len(final_items)})
    all_qa, all_mcq = [], []
    for it in final_items:
        q = questions_for_item({**it, "checked": True,
                                "source_text": it["body_text"]})
        all_qa.extend(q.get("qa", []))
        all_mcq.extend(q.get("mcq", []))
    # Proposal 9: analytical questions, max 2 per edition, only from
    # score-3 items, in page order (score desc, then newest first —
    # the same order build_page uses). They are NOT SRS cards.
    ranked_items = sorted(final_items,
                          key=lambda it: it.get("published", ""),
                          reverse=True)
    ranked_items = sorted(ranked_items, key=lambda it: -it["score"])
    all_analytical = analytical_for_items(ranked_items)
    questions_path = _save_json(outdir / f"questions-{date}.json",
               {"date": date, "qa": all_qa, "mcq": all_mcq,
                "analytical": all_analytical})
    run_state.record_stage("step8_questions", "complete", inputs={"date": date, "final_items": len(final_items)}, outputs=[questions_path], metrics={"qa": len(all_qa), "mcq": len(all_mcq), "analytical": len(all_analytical)})
    stats["qa"] = len(all_qa)
    stats["mcq"] = len(all_mcq)
    stats["analytical"] = len(all_analytical)
    stats["facts_en_items"] = sum(
        1 for sec in page["sections"].values() for it in sec
        if it.get("facts_en"))
    print(f"[run] step8: {len(all_qa)} Q&A, {len(all_mcq)} MCQ, "
          f"{len(all_analytical)} analytical; "
          f"facts_en on {stats['facts_en_items']}/{stats['page_items']} "
          f"page items")

    # ---- Step 9 (SRS cards) ------------------------------------------
    run_state.record_stage("step9_srs", "running", inputs={"date": date, "questions_sha256": sha256_file(questions_path)})
    # The returned QA/MCQ dicts already carry "checked": true (Step 8
    # sets it only when the source quote is verified verbatim).
    cards = build_cards(all_qa + all_mcq, date)
    srs_path = _save_json(outdir / f"srs-{date}.json", cards)
    run_state.record_stage("step9_srs", "complete", inputs={"date": date, "questions_sha256": sha256_file(questions_path)}, outputs=[srs_path], metrics={"cards": len(cards.get("cards", []))})
    stats["srs_cards"] = len(cards.get("cards", []))
    print(f"[run] step9: {stats['srs_cards']} SRS cards")

    # ---- Step 10 (vocabulary) ----------------------------------------
    run_state.record_stage("step10_vocab", "running", inputs={"date": date, "final_items": len(final_items)})
    # Deterministic extraction from the kept articles' fact lists;
    # revision words come from the previous editions' word lists
    # (last v2 dry-run vocab, else the v1 editions dir).
    vocab = build_vocab(final_items, date, runs_dir=HERE / "runs",
                        editions_dir=HERE.parent / "editions")
    vocab_path = _save_json(outdir / f"vocab-{date}.json", vocab)
    run_state.record_stage("step10_vocab", "complete", inputs={"date": date, "final_items": len(final_items)}, outputs=[vocab_path], metrics=vocab.get("stats", {}))
    stats["vocab"] = vocab["stats"]
    print(f"[run] step10: {len(vocab['words'])} words, "
          f"{len(vocab['phrases'])} phrases, "
          f"{len(vocab['revision_words'])} revision words"
          + (" (SHORT: %s)" % vocab["stats"] if vocab["stats"]["short_words"]
             or vocab["stats"]["short_phrases"]
             or vocab["stats"]["short_revision"] else ""))

    # ---- Persist final items (2026-11-15, converter support) ------------
    # convert_to_app.py reads this file for Bangla structured facts,
    # why_important_bn and body text (e.g. a second phrase-example
    # sentence). The converter works without it (fallbacks), but the
    # 15 Nov run predates this line, so that run has no items file.
    _save_json(outdir / f"items-{date}.json",
               {"date": date, "items": final_items})
    print(f"[run] final items written: {outdir}/items-{date}.json "
          f"({len(final_items)} items)")

    # ---- Edition file --------------------------------------------------
    edition = {"date": date, "engine": "v2", "stats": stats,
               "metadata_only_archive": metadata_archive_path.name,
               "page": page, "qa": all_qa, "mcq": all_mcq,
               "analytical": all_analytical,
               "srs_cards": stats["srs_cards"], "vocab": vocab}
    _save_json(outdir / f"edition-{date}.json", edition)
    edition_path = outdir / f"edition-{date}.json"
    print(f"[run] edition written: {edition_path}")
    manifest_paths = sorted(
        p for p in outdir.iterdir()
        if p.is_file() and p.name not in ("run-state.json", "run-events.jsonl", ".run.lock", f"artifact-manifest-{date}.json")
        and not p.name.endswith(".tmp")
    )
    manifest = artifact_manifest(manifest_paths, base_dir=outdir)
    manifest_path = outdir / f"artifact-manifest-{date}.json"
    _save_json(manifest_path, manifest)
    run_state.record_stage(
        "edition_build", "complete",
        inputs={"date": date, "edition_sha256": sha256_file(edition_path)},
        outputs=[edition_path, outdir / f"items-{date}.json",
                 outdir / f"page-{date}.json", outdir / f"questions-{date}.json",
                 outdir / f"srs-{date}.json", outdir / f"vocab-{date}.json"],
        metrics={"artifacts": len(manifest_paths),
                 "manifest_fingerprint": manifest["manifest_fingerprint"]})
    run_state.finish("completed", edition=edition_path.name,
                     artifact_manifest=manifest_path.name,
                     collected=stats.get("collected", 0))
    print(f"[run] artifact manifest: {manifest_path} ({manifest['manifest_fingerprint']})")
    return stats


def main():
    ap = argparse.ArgumentParser(description="Sarangsho Plus engine v2 dry run")
    ap.add_argument("--date", required=True, help="edition date YYYY-MM-DD")
    ap.add_argument("--fresh", action="store_true",
                    help="re-collect Step 1 instead of reusing the batch")
    ap.add_argument("--resume", action="store_true",
                    help="resume Step 1 only from a verified rights-fingerprinted checkpoint")
    args = ap.parse_args()
    stats = run(args.date, fresh=args.fresh, resume=args.resume)
    print(json.dumps(stats, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
