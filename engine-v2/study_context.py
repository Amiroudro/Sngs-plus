"""Curated, source-linked context for supported study stories."""

import re

from concept_chains import POLICY_RATE_ARTICLE, POLICY_RATE_SOURCE

PARIS_SOURCE = "https://unfccc.int/process-and-meetings/the-paris-agreement"


def _node(identifier, name, text, source_url, source_name):
    return {"id": identifier, "label_bn": name, "detail_bn": text,
            "source_url": source_url, "source_name": source_name}


def attach_study_context(stories, edition_date):
    for story in stories:
        urls = {str(source.get("url", "")).split("?", 1)[0]
                for source in story.get("sources", []) if isinstance(source, dict)}
        if POLICY_RATE_ARTICLE in urls:
            story["knowledge_map"] = {
                "nodes": [
                    _node("rate", "নীতিসুদহার", "কেন্দ্রীয় ব্যাংকের নির্ধারিত সুদের হার ব্যাংকের ঋণ ও আমানতের সুদকে প্রভাবিত করতে পারে।",
                          POLICY_RATE_SOURCE, "Bank of England"),
                    _node("credit", "ঋণের খরচ", "ঋণের সুদ কমলে ধার নেওয়া সস্তা হতে পারে।",
                          POLICY_RATE_SOURCE, "Bank of England"),
                    _node("demand", "চাহিদা", "ধার নেওয়া সস্তা হলে পরিবার ও ব্যবসা ব্যয় বাড়াতে পারে।",
                          POLICY_RATE_SOURCE, "Bank of England"),
                    _node("prices", "মূল্যস্ফীতি", "চাহিদা বাড়লে দামের ওপর ঊর্ধ্বমুখী চাপ তৈরি হতে পারে।",
                          POLICY_RATE_SOURCE, "Bank of England"),
                ],
                "edges": [
                    {"from": "rate", "to": "credit", "label_bn": "ব্যাংকের সুদে প্রভাব ফেলে", "source_url": POLICY_RATE_SOURCE},
                    {"from": "credit", "to": "demand", "label_bn": "ধার ও ব্যয়ের সিদ্ধান্তে প্রভাব ফেলে", "source_url": POLICY_RATE_SOURCE},
                    {"from": "demand", "to": "prices", "label_bn": "দামের ওপর চাপ তৈরি করতে পারে", "source_url": POLICY_RATE_SOURCE},
                ],
            }
        # These are treaty milestones. They are background to the news,
        # rather than inferred dates about the current article.
        headline = story.get("headline") or ""
        if not re.search(r"\b(?:COP31|Paris Agreement)\b|কপ\s*[৩3][১1]|প্যারিস চুক্তি",
                         headline, re.IGNORECASE):
            continue
        milestones = (
            ("2015-12-12", "প্যারিস চুক্তি গৃহীত হয়", "কপ২১-এ গৃহীত চুক্তিটি আন্তর্জাতিক জলবায়ু সহযোগিতার কাঠামো নির্ধারণ করে।"),
            ("2016-11-04", "প্যারিস চুক্তি কার্যকর হয়", "গৃহীত হওয়ার দিন ও কার্যকর হওয়ার দিন আলাদা।"),
        )
        timeline = [
            {"date": day, "title_bn": title, "why_bn": why, "category": "background",
             "source_name": "UNFCCC", "source_url": PARIS_SOURCE}
            for day, title, why in milestones if day <= edition_date
        ]
        if len(timeline) > 1:
            story["timeline"] = timeline
